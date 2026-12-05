#include <CoreFoundation/CoreFoundation.h>
#include <dlfcn.h>
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <mach-o/dyld.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define EXPORT __attribute__((visibility("default")))

typedef struct { double x, y; } SLPoint;
typedef struct { double x, y, w, h; } SLRect;
typedef struct { double m[16]; } SLTransform3D;

/* Reverted client-side workaround: match arm64e SkyLight (Has = false),
   while preserving a clean 128-byte CATransform3DIdentity ABI return. */
EXPORT bool SLEventHasLocalToDesktopTransform(void *event) {
    (void)event;
    return false;
}

EXPORT SLTransform3D SLEventGetLocalToDesktopTransform(void *event) {
    (void)event;
    SLTransform3D t;
    memset(&t, 0, sizeof(t));
    t.m[0]  = 1.0;
    t.m[5]  = 1.0;
    t.m[10] = 1.0;
    t.m[15] = 1.0;
    return t;
}

EXPORT void SLEventSetLocalToDesktopTransform(void *event, SLTransform3D xform) {
    (void)event;
    (void)xform;
}

/* WindowServer-only remote_region::event_routing_location vtable hook */
typedef SLPoint       (*fn_routing_loc_t)(const void *reg, const void *ev);
typedef SLTransform3D (*fn_from_win_xform_t)(const void *reg);
typedef SLRect        (*fn_region_bbox_t)(const void *rgn);
typedef void *        (*fn_ca_ctx_by_id_t)(uint32_t cid);
typedef void          (*fn_ca_ctx_lock_t)(void *ctx);
typedef void          (*fn_ca_ctx_unlock_t)(void *ctx);
typedef void *        (*fn_ca_ctx_copy_bounds_t)(void *ctx);
typedef void          (*fn_ca_release_t)(void *obj);

enum {
    OFF_VT_SLOT_PRIMARY = 0x582260,
    OFF_VT_SLOT_THN32   = 0x5823a0,
    OFF_ORIG_PRIMARY    = 0x3feec8,
    OFF_ORIG_THN32      = 0x3ff3ae,
    OFF_FROM_WIN_XFORM  = 0x3f42a8,
    OFF_REG_LOCAL_SHAPE = 0x80,
    OFF_REG_CONTEXT_ID  = 0x1b8,
    OFF_THN32_DELTA     = 0x20,
};

static fn_routing_loc_t        g_orig_primary       = NULL;
static fn_from_win_xform_t     g_from_win_xform     = NULL;
static fn_region_bbox_t        g_region_bbox        = NULL;
static fn_ca_ctx_by_id_t       g_ca_ctx_by_id       = NULL;
static fn_ca_ctx_lock_t        g_ca_ctx_lock        = NULL;
static fn_ca_ctx_unlock_t      g_ca_ctx_unlock      = NULL;
static fn_ca_ctx_copy_bounds_t g_ca_ctx_copy_bounds = NULL;
static fn_ca_release_t         g_ca_release         = NULL;

static uint32_t g_logged_cids[64];
static int      g_logged_count = 0;

static bool rect_sane(SLRect r) {
    return isfinite(r.x) && isfinite(r.y) && isfinite(r.w) && isfinite(r.h) &&
           r.h > 0.0 && r.h < 32768.0;
}

static void log_once_per_cid(uint32_t cid, double m22, double ty,
                             bool have_lb, SLRect lb,
                             bool have_cb, SLRect cb,
                             const char *src, double axis,
                             double old_y, double new_y) {
    if (g_logged_count >= 64) return;
    for (int i = 0; i < g_logged_count; i++) {
        if (g_logged_cids[i] == cid) return;
    }
    g_logged_cids[g_logged_count++] = cid;
    if (!getenv("HAO_WS_FLIP_DIAG")) return;
    FILE *f = fopen("/tmp/ws_flip_diag.log", "a");
    if (!f) return;
    fprintf(f,
            "cid=0x%x m22=%.2f ty=%.1f lb=%d(%.1f,%.1f,%.1f,%.1f) "
            "cb=%d(%.1f,%.1f,%.1f,%.1f) src=%s axis=%.1f y:%.1f->%.1f\n",
            cid, m22, ty,
            have_lb ? 1 : 0, lb.x, lb.y, lb.w, lb.h,
            have_cb ? 1 : 0, cb.x, cb.y, cb.w, cb.h,
            src, axis, old_y, new_y);
    fclose(f);
}

static SLPoint ws_route_loc_common(const void *reg, const void *ev) {
    SLPoint pt = g_orig_primary(reg, ev);
    if (!reg || !g_from_win_xform || !g_region_bbox) return pt;

    SLTransform3D xf = g_from_win_xform(reg);
    if (xf.m[5] < 0.0) {
        SLRect lb = {0, 0, 0, 0};
        SLRect cb = {0, 0, 0, 0};
        bool have_lb = false;
        bool have_cb = false;

        const void *local_shape = *(const void *const *)((const uint8_t *)reg + OFF_REG_LOCAL_SHAPE);
        if (local_shape) {
            lb = g_region_bbox(local_shape);
            have_lb = rect_sane(lb);
        }

        uint32_t cid = *(const uint32_t *)((const uint8_t *)reg + OFF_REG_CONTEXT_ID);
        if (cid && g_ca_ctx_by_id && g_ca_ctx_lock && g_ca_ctx_unlock &&
            g_ca_ctx_copy_bounds && g_ca_release) {
            void *ctx = g_ca_ctx_by_id(cid);
            if (ctx) {
                g_ca_ctx_lock(ctx);
                void *ctx_rgn = g_ca_ctx_copy_bounds(ctx);
                g_ca_ctx_unlock(ctx);
                g_ca_release(ctx);
                if (ctx_rgn) {
                    cb = g_region_bbox(ctx_rgn);
                    CFRelease(ctx_rgn);
                    have_cb = rect_sane(cb);
                }
            }
        }

        double axis = 0.0;
        const char *src = "none";
        if (have_cb && cb.y >= -1.0) {
            axis = cb.y + cb.h;
            src = "ctx";
        } else if (have_lb) {
            axis = 2.0 * lb.y + lb.h;
            src = "local";
        } else if (have_cb) {
            axis = cb.y + cb.h;
            src = "ctx_neg";
        }

        if (axis > 0.0) {
            double old_y = pt.y;
            pt.y = axis - old_y;
            log_once_per_cid(cid, xf.m[5], xf.m[13], have_lb, lb, have_cb, cb,
                             src, axis, old_y, pt.y);
        }
    }
    return pt;
}

static SLPoint hook_remote_loc_primary(const void *reg, const void *ev) {
    return ws_route_loc_common(reg, ev);
}

static SLPoint hook_remote_loc_thn32(const void *subobj, const void *ev) {
    const void *reg = (const uint8_t *)subobj - OFF_THN32_DELTA;
    return ws_route_loc_common(reg, ev);
}

static void *resolve_sym(void *fallback_handle, const char *name) {
    void *p = dlsym(RTLD_DEFAULT, name);
    if (!p && fallback_handle) p = dlsym(fallback_handle, name);
    return p;
}

static bool find_skylight_original_slide(uintptr_t *out_base) {
    const char *suffix = "/SkyLightOriginal";
    size_t slen = strlen(suffix);
    uint32_t n = _dyld_image_count();
    for (uint32_t i = 0; i < n; i++) {
        const char *name = _dyld_get_image_name(i);
        if (!name) continue;
        size_t len = strlen(name);
        if (len >= slen && strcmp(name + len - slen, suffix) == 0) {
            *out_base = (uintptr_t)_dyld_get_image_vmaddr_slide(i);
            return true;
        }
    }
    return false;
}

static void write_status(const char *msg, uintptr_t a, uintptr_t b, int ca_ok) {
    if (!getenv("HAO_WS_FLIP_DIAG")) return;
    FILE *f = fopen("/tmp/ws_patch_status.txt", "w");
    if (!f) return;
    fprintf(f, "%s a=0x%lx b=0x%lx ca=%d\n", msg, (unsigned long)a, (unsigned long)b, ca_ok);
    fclose(f);
}

__attribute__((constructor))
static void ws_install_remote_region_hook(void) {
    const char *prog = getprogname();
    if (!prog || strcmp(prog, "WindowServer") != 0) return;

    uintptr_t base = 0;
    if (!find_skylight_original_slide(&base)) {
        write_status("err:no_skylight_original", 0, 0, 0);
        return;
    }

    void *cg = dlopen("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics", RTLD_NOLOAD);
    g_region_bbox = (fn_region_bbox_t)resolve_sym(cg, "CGRegionGetBoundingBox");
    if (!g_region_bbox) {
        write_status("err:no_bbox_sym", base, 0, 0);
        return;
    }

    void *qc = dlopen("/System/Library/Frameworks/QuartzCore.framework/QuartzCore", RTLD_NOLOAD);
    g_ca_ctx_by_id       = (fn_ca_ctx_by_id_t)resolve_sym(qc, "CARenderContextById");
    g_ca_ctx_lock        = (fn_ca_ctx_lock_t)resolve_sym(qc, "CARenderContextLock");
    g_ca_ctx_unlock      = (fn_ca_ctx_unlock_t)resolve_sym(qc, "CARenderContextUnlock");
    g_ca_ctx_copy_bounds = (fn_ca_ctx_copy_bounds_t)resolve_sym(qc, "CARenderContextCopyBoundsRegion");
    g_ca_release         = (fn_ca_release_t)resolve_sym(qc, "CARenderRelease");
    int ca_ok = (g_ca_ctx_by_id && g_ca_ctx_lock && g_ca_ctx_unlock &&
                 g_ca_ctx_copy_bounds && g_ca_release) ? 1 : 0;

    uintptr_t *slot1 = (uintptr_t *)(base + OFF_VT_SLOT_PRIMARY);
    uintptr_t *slot2 = (uintptr_t *)(base + OFF_VT_SLOT_THN32);
    uintptr_t  exp1  = base + OFF_ORIG_PRIMARY;
    uintptr_t  exp2  = base + OFF_ORIG_THN32;

    if (*slot1 != exp1 || *slot2 != exp2) {
        write_status("err:slot_mismatch", *slot1, *slot2, ca_ok);
        return;
    }

    g_orig_primary   = (fn_routing_loc_t)exp1;
    g_from_win_xform = (fn_from_win_xform_t)(base + OFF_FROM_WIN_XFORM);

    mach_vm_address_t page = (mach_vm_address_t)slot1 & ~(mach_vm_address_t)0xfff;
    kern_return_t kr = mach_vm_protect(mach_task_self(), page, 0x1000, FALSE,
                                       VM_PROT_READ | VM_PROT_WRITE);
    if (kr != KERN_SUCCESS) {
        kr = mach_vm_protect(mach_task_self(), page, 0x1000, FALSE,
                             VM_PROT_READ | VM_PROT_WRITE | VM_PROT_COPY);
    }
    if (kr != KERN_SUCCESS) {
        write_status("err:vm_protect", (uintptr_t)kr, (uintptr_t)page, ca_ok);
        return;
    }

    *slot1 = (uintptr_t)&hook_remote_loc_primary;
    *slot2 = (uintptr_t)&hook_remote_loc_thn32;
    write_status("ok:patched", base, (uintptr_t)slot2, ca_ok);
}

/* Preserved stubs from original SkyLight shim */
EXPORT int SLSIsDisplayModeGenlock(void) { return 0; }
EXPORT int SLSPackagesCancelWindowDrag(void) { return 0; }
EXPORT int SLSTransactionClearWindowCornerRadii(void) { return 0; }
EXPORT int SLSTransactionSetWindowCornerRadii(void) { return 0; }
EXPORT int SLSTransactionSetWindowDirectTouchEventShape(void) { return 0; }
EXPORT int SLSTransactionSetWindowDirectTouchEventShapePath(void) { return 0; }
EXPORT int SLSTransactionSetWindowDirectTouchResizeEventShape(void) { return 0; }
EXPORT void *SLSDisplayCopyCADisplayUniqueID(void) { return NULL; }
EXPORT void *SLSDisplayCopyDisplaySyncSessionUUID(void) { return NULL; }
EXPORT double SLSGetDisplayModeGenlockClockMultiplier(void) { return 0.0; }
EXPORT int SLSGetServerPID(void) { return 0; }
EXPORT int SLSWindowRegisterForSystemGestures(void) { return 0; }

EXPORT void *SLSDisplayGetCornerRadii(void *arg) {
    if (((uintptr_t)arg >> 32) != 0) {
        memset(arg, 0, 32);
        return arg;
    }
    return NULL;
}

EXPORT uint64_t sls_gesture_trait_window_drag(void)
    __asm__("_$s8Gestures12GestureTraitV8SkyLightE10windowDragACvgZ");
EXPORT uint64_t sls_gesture_trait_window_drag(void) { return 0; }

EXPORT uint32_t sls_remote_gesture_encoding_key(uint32_t key)
    __asm__("_$s8SkyLight35SLSRemoteGestureRecognizerContainerV11encodingKey3forSis6UInt32V_tFZ");
EXPORT uint32_t sls_remote_gesture_encoding_key(uint32_t key) { return key; }

EXPORT const CFStringRef kSLSCoordinatedGlassAppearanceSettingsChangeNotificationName =
    CFSTR("kSLSCoordinatedGlassAppearanceSettingsChangeNotificationName");
EXPORT const CFStringRef kSLSAssessmentModeIncludeMenuBarKey =
    CFSTR("kSLSAssessmentModeIncludeMenuBarKey");
EXPORT const CFStringRef kSLSDisplaySyncSessionNotificationInitialized =
    CFSTR("com.apple.SkyLight.DisplaySyncSession.Notification.Initialized");
EXPORT const CFStringRef kSLSDisplaySyncSessionNotificationStarted =
    CFSTR("com.apple.SkyLight.DisplaySyncSession.Notification.Started");
EXPORT const CFStringRef kSLSDisplaySyncSessionUUID =
    CFSTR("com.apple.SkyLight.DisplaySyncSession.UUID");
