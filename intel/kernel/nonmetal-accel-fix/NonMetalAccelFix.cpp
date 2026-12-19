#include <Headers/kern_api.hpp>
#include <Headers/kern_patcher.hpp>
#include <Headers/kern_util.hpp>
#include <Headers/plugin_start.hpp>
#include <IOKit/IOLib.h>
#include <IOKit/IOService.h>
#include <libkern/c++/OSBoolean.h>
#include <libkern/c++/OSDictionary.h>
#include <libkern/c++/OSObject.h>
#include <libkern/c++/OSString.h>
#include <string.h>
#include <sys/sysctl.h>

static constexpr size_t kRootSlots = 0x900 / sizeof(uintptr_t);
static constexpr size_t kSurfSlots = 0x380 / sizeof(uintptr_t);

static uintptr_t sRootVtable[2 + kRootSlots] = {};
static uintptr_t sSurfVtable[2 + kSurfSlots] = {};
static bool sRootVtableReady = false;
static bool sSurfVtableReady = false;
static mach_vm_address_t sSymGRoot = 0;

using RootStartFn      = bool (*)(void *, void *);
using SurfInit4Fn      = bool (*)(void *, void *, void *, void *, void *);
using CopyValueCStrFn  = OSObject *(*)(const void *self, const char *key, uint32_t *flags);
using SurfBoolGetterFn = bool (*)(const void *self);

static RootStartFn      origRootStart     = nullptr;
static SurfInit4Fn      origSurfInit4     = nullptr;
static CopyValueCStrFn  origCopyValueCStr = nullptr;
static SurfBoolGetterFn fnIsDisplayable   = nullptr;
static SurfBoolGetterFn fnIsPixelCasting  = nullptr;

static const char *sKeyCreationProps = nullptr;
static const char *sKeyIsDisplayable = nullptr;
static const char *sKeyPixelCasting  = nullptr;

static int sErrRootStart  = -1;
static int sErrSurfInit4  = -1;
static int sErrSetPurg    = -1;
static int sErrFlushPC    = -1;
static int sErrCopyVal    = -1;
static int sErrDispCast   = -1;
static int sErrIoaPlane1  = -1;
static int sErrIoaPlane2  = -1;
static int sErrIoaShared1 = -1;
static int sErrIoaShared2 = -1;
static int sErrIoaMemD1   = -1;
static int sErrIoaMemD2     = -1;
static int sErrIoaSurfID1   = -1;
static int sErrIoaSurfID2   = -1;
static int sErrIoaSurfID3   = -1;
static int sErrIoaCacheCtrl = -1;
static int sErrAmd1         = -1;
static int sErrAmd2         = -1;
static int sErrUpdLim       = -1;
static int sErrSurfRel      = -1;
static int sErrHdMemD1      = -1;
static int sErrHdMemD2      = -1;
static int sErrHdPlane1     = -1;

static int sUnmappedRootHits = 0;
static int sUnmappedSurfHits = 0;
static int sCopyValCalls     = 0;
static int sCopyValOrigHit   = 0;
static int sSynthPropsHits   = 0;
static int sSynthDispTrue    = 0;
static int sLastUnmappedRoot = 0;
static int sLastUnmappedSurf = 0;
static bool sSysctlRegistered = false;

SYSCTL_INT(_debug, OID_AUTO, nmaccel_unmap_root,       CTLFLAG_RD | CTLFLAG_LOCKED, &sUnmappedRootHits, 0, "");
SYSCTL_INT(_debug, OID_AUTO, nmaccel_last_unmap_root,  CTLFLAG_RD | CTLFLAG_LOCKED, &sLastUnmappedRoot, 0, "");
SYSCTL_INT(_debug, OID_AUTO, nmaccel_unmap_surf,       CTLFLAG_RD | CTLFLAG_LOCKED, &sUnmappedSurfHits, 0, "");
SYSCTL_INT(_debug, OID_AUTO, nmaccel_last_unmap_surf,  CTLFLAG_RD | CTLFLAG_LOCKED, &sLastUnmappedSurf, 0, "");
SYSCTL_INT(_debug, OID_AUTO, nmaccel_copyval_calls,    CTLFLAG_RD | CTLFLAG_LOCKED, &sCopyValCalls,     0, "");
SYSCTL_INT(_debug, OID_AUTO, nmaccel_copyval_orig_hit, CTLFLAG_RD | CTLFLAG_LOCKED, &sCopyValOrigHit,   0, "");
SYSCTL_INT(_debug, OID_AUTO, nmaccel_synth_hits,       CTLFLAG_RD | CTLFLAG_LOCKED, &sSynthPropsHits,   0, "");
SYSCTL_INT(_debug, OID_AUTO, nmaccel_synth_disp1,      CTLFLAG_RD | CTLFLAG_LOCKED, &sSynthDispTrue,    0, "");

static void registerSysctls() {
  if (sSysctlRegistered) return;
  sysctl_register_oid(&sysctl__debug_nmaccel_unmap_root);
  sysctl_register_oid(&sysctl__debug_nmaccel_last_unmap_root);
  sysctl_register_oid(&sysctl__debug_nmaccel_unmap_surf);
  sysctl_register_oid(&sysctl__debug_nmaccel_last_unmap_surf);
  sysctl_register_oid(&sysctl__debug_nmaccel_copyval_calls);
  sysctl_register_oid(&sysctl__debug_nmaccel_copyval_orig_hit);
  sysctl_register_oid(&sysctl__debug_nmaccel_synth_hits);
  sysctl_register_oid(&sysctl__debug_nmaccel_synth_disp1);
  sSysctlRegistered = true;
}

static void publishStatus() {
  if (!IOService::getResourceService()) return;
  char buf[512];
  snprintf(buf, sizeof(buf),
           "NonMetalAccelFix v1.0.9 rootVT=%d surfVT=%d setPurg=%d flushPC=%d copyVal=%d dispCast=%d "
           "rStart=%d sInit=%d ioaP1=%d ioaP2=%d ioaS1=%d ioaS2=%d ioaMD1=%d ioaMD2=%d "
           "id1=%d id2=%d id3=%d dcc=%d amd1=%d amd2=%d hdMD1=%d hdMD2=%d hdP1=%d updLim=%d surfRel=%d sysctlReg=%d "
           "synth=%d unmapR=%d(0x%x) unmapS=%d(0x%x)",
           sRootVtableReady ? 1 : 0,
           sSurfVtableReady ? 1 : 0,
           sErrSetPurg, sErrFlushPC, sErrCopyVal, sErrDispCast,
           sErrRootStart, sErrSurfInit4,
           sErrIoaPlane1, sErrIoaPlane2,
           sErrIoaShared1, sErrIoaShared2,
           sErrIoaMemD1, sErrIoaMemD2,
           sErrIoaSurfID1, sErrIoaSurfID2, sErrIoaSurfID3, sErrIoaCacheCtrl,
           sErrAmd1, sErrAmd2, sErrHdMemD1, sErrHdMemD2, sErrHdPlane1, sErrUpdLim, sErrSurfRel,
           sSysctlRegistered ? 1 : 0,
           sSynthPropsHits,
           sUnmappedRootHits, static_cast<unsigned>(sLastUnmappedRoot),
           sUnmappedSurfHits, static_cast<unsigned>(sLastUnmappedSurf));
  if (auto *s = OSString::withCString(buf)) {
    IOService::publishResource("NonMetalAccelFixStatus", s);
    s->release();
  }
}

template <size_t Off>
static uint64_t rootFallback(void *self) {
  __atomic_store_n(&sLastUnmappedRoot, static_cast<int>(Off), __ATOMIC_RELAXED);
  int hits = __atomic_add_fetch(&sUnmappedRootHits, 1, __ATOMIC_RELAXED);
  if (hits <= 16) {
    IOLog("nonmetal-accel: UNMAPPED IOSurfaceRoot slot +0x%zx (self=%p, hit=%d)\n", Off, self, hits);
  }
  return 0;
}

template <size_t Off>
static uint64_t surfFallback(void *self) {
  __atomic_store_n(&sLastUnmappedSurf, static_cast<int>(Off), __ATOMIC_RELAXED);
  int hits = __atomic_add_fetch(&sUnmappedSurfHits, 1, __ATOMIC_RELAXED);
  if (hits <= 16) {
    IOLog("nonmetal-accel: UNMAPPED IOSurface slot +0x%zx (self=%p, hit=%d)\n", Off, self, hits);
  }
  return 0;
}

template <size_t Off, size_t End>
struct FillRootFallback {
  static void apply(uintptr_t *vt) {
    vt[2 + Off / sizeof(uintptr_t)] = reinterpret_cast<uintptr_t>(&rootFallback<Off>);
    FillRootFallback<Off + sizeof(uintptr_t), End>::apply(vt);
  }
};
template <size_t End>
struct FillRootFallback<End, End> {
  static void apply(uintptr_t *) {}
};

template <size_t Off, size_t End>
struct FillSurfFallback {
  static void apply(uintptr_t *vt) {
    vt[2 + Off / sizeof(uintptr_t)] = reinterpret_cast<uintptr_t>(&surfFallback<Off>);
    FillSurfFallback<Off + sizeof(uintptr_t), End>::apply(vt);
  }
};
template <size_t End>
struct FillSurfFallback<End, End> {
  static void apply(uintptr_t *) {}
};

static inline bool isKernelPtr(mach_vm_address_t addr) {
  return addr >= 0xffffff0000000000ULL;
}

static inline void installRootVptr(void *obj) {
  if (obj && sRootVtableReady) {
    *reinterpret_cast<uintptr_t **>(obj) = &sRootVtable[2];
  }
}

static inline void installSurfVptr(void *obj) {
  if (obj && sSurfVtableReady) {
    *reinterpret_cast<uintptr_t **>(obj) = &sSurfVtable[2];
  }
}

static void swapExistingGRoot(const char *where) {
  if (!isKernelPtr(sSymGRoot) || !sRootVtableReady) return;
  void *curRoot = *reinterpret_cast<void **>(sSymGRoot);
  if (curRoot && *reinterpret_cast<uintptr_t **>(curRoot) != &sRootVtable[2]) {
    installRootVptr(curRoot);
    IOLog("nonmetal-accel: swapped gIOSurfaceRoot=%p in %s\n", curRoot, where);
  }
}

static bool hookedRootStart(void *self, void *provider) {
  bool ok = origRootStart ? origRootStart(self, provider) : false;
  if (ok) {
    installRootVptr(self);
    IOLog("nonmetal-accel: swapped IOSurfaceRoot vptr in start (%p)\n", self);
  }
  return ok;
}

static bool hookedSurfInit4(void *self, void *root, void *task, void *props, void *parent) {
  bool ok = origSurfInit4 ? origSurfInit4(self, root, task, props, parent) : false;
  if (ok) {
    installSurfVptr(self);
  }
  return ok;
}

static OSObject *hookedCopyValueCStr(const void *self, const char *key, uint32_t *flags) {
  __atomic_add_fetch(&sCopyValCalls, 1, __ATOMIC_RELAXED);
  bool matchCreation = key && (
      (sKeyCreationProps && (key == sKeyCreationProps || strcmp(key, sKeyCreationProps) == 0)) ||
      (strcmp(key, "IOSurfaceCreationProperties") == 0));

  OSObject *ret = origCopyValueCStr ? origCopyValueCStr(self, key, flags) : nullptr;
  if (ret) {
    if (matchCreation) {
      __atomic_add_fetch(&sCopyValOrigHit, 1, __ATOMIC_RELAXED);
    }
    return ret;
  }
  if (!key) return nullptr;

  if (matchCreation) {
    if (OSDictionary *dict = OSDictionary::withCapacity(2)) {
      bool disp = fnIsDisplayable  ? fnIsDisplayable(self)  : false;
      bool cast = fnIsPixelCasting ? fnIsPixelCasting(self) : false;
      const char *kDisp = sKeyIsDisplayable ? sKeyIsDisplayable : "IOSurfaceIsDisplayable";
      const char *kCast = sKeyPixelCasting  ? sKeyPixelCasting  : "IOSurfacePixelCastingAllowed";
      dict->setObject(kDisp, disp ? kOSBooleanTrue : kOSBooleanFalse);
      dict->setObject(kCast, cast ? kOSBooleanTrue : kOSBooleanFalse);
      int hits = __atomic_add_fetch(&sSynthPropsHits, 1, __ATOMIC_RELAXED);
      if (disp) {
        __atomic_add_fetch(&sSynthDispTrue, 1, __ATOMIC_RELAXED);
      }
      if (hits <= 8) {
        IOLog("nonmetal-accel: synth creationProps disp=%d cast=%d (hit=%d)\n",
              disp ? 1 : 0, cast ? 1 : 0, hits);
      }
      return dict;
    }
  }
  return nullptr;
}

static const char *pathIOSurface[] {
  "/System/Library/Extensions/IOSurface.kext/Contents/MacOS/IOSurface"
};
static const char *pathIOAccel2[] {
  "/System/Library/Extensions/IOAcceleratorFamily2.kext/Contents/MacOS/IOAcceleratorFamily2"
};
static const char *pathAMD3000[] {
  "/System/Library/Extensions/AMDRadeonX3000.kext/Contents/MacOS/AMDRadeonX3000"
};
static const char *pathHD3000[] {
  "/System/Library/Extensions/AppleIntelHD3000Graphics.kext/Contents/MacOS/AppleIntelHD3000Graphics"
};

enum KextIdx : size_t {
  kIdxIOSurface = 0,
  kIdxIOAccel2  = 1,
  kIdxAMD3000   = 2,
  kIdxHD3000    = 3,
};

static KernelPatcher::KextInfo kextList[] {
  { "com.apple.iokit.IOSurface", pathIOSurface, arrsize(pathIOSurface),
    {true}, {}, KernelPatcher::KextInfo::Unloaded },
  { "com.apple.iokit.IOAcceleratorFamily2", pathIOAccel2, arrsize(pathIOAccel2),
    {true}, {}, KernelPatcher::KextInfo::Unloaded },
  { "com.apple.kext.AMDRadeonX3000", pathAMD3000, arrsize(pathAMD3000),
    {true}, {}, KernelPatcher::KextInfo::Unloaded },
  { "com.apple.driver.AppleIntelHD3000Graphics", pathHD3000, arrsize(pathHD3000),
    {true}, {}, KernelPatcher::KextInfo::Unloaded },
};

static bool sPatchedIOSurface = false;
static bool sPatchedIOAccel2  = false;
static bool sPatchedAMD3000   = false;
static bool sPatchedHD3000    = false;

static mach_vm_address_t resolveOrLog(KernelPatcher &patcher, size_t idx, const char *sym) {
  patcher.clearError();
  mach_vm_address_t addr = patcher.solveSymbol(idx, sym);
  if (!addr) {
    patcher.clearError();
    addr = patcher.solveSymbol(KernelPatcher::KernelID, sym);
  }
  if (!addr) {
    IOLog("nonmetal-accel: missing symbol: %s\n", sym);
    patcher.clearError();
  }
  return addr;
}

static const char *readCStrSym(KernelPatcher &patcher, size_t idx, const char *sym) {
  auto addr = resolveOrLog(patcher, idx, sym);
  if (!isKernelPtr(addr)) return nullptr;
  const char *val = *reinterpret_cast<const char * const *>(addr);
  return isKernelPtr(reinterpret_cast<mach_vm_address_t>(val)) ? val : nullptr;
}

static void patchIOSurface(KernelPatcher &patcher, size_t idx) {
  if (sPatchedIOSurface) return;

  // 1. Extended IOSurfaceRoot shadow vtable (+0x000..+0x848 copied verbatim)
  auto origRootVT = resolveOrLog(patcher, idx, "__ZTV13IOSurfaceRoot");
  auto fnLookup   = resolveOrLog(patcher, idx, "__ZN13IOSurfaceRoot13lookupSurfaceEjP4task");
  auto fnGenID    = resolveOrLog(patcher, idx, "__ZN13IOSurfaceRoot27generateUniqueAcceleratorIDEPv");
  auto fnUpdLim   = resolveOrLog(patcher, idx, "__ZN13IOSurfaceRoot12updateLimitsEjjjjj");
  sErrUpdLim      = isKernelPtr(fnUpdLim) ? 0 : 1;
  auto fnDesc     = resolveOrLog(patcher, idx, "__ZN13IOSurfaceRoot19describeAllocationsEPvPFvS0_P18IOMemoryDescriptorjPiiE");
  auto fnTermDC   = resolveOrLog(patcher, idx, "__ZN13IOSurfaceRoot36terminateDeviceCachesWithAcceleratorEPv");
  auto fnRootStrt = resolveOrLog(patcher, idx, "__ZN13IOSurfaceRoot5startEP9IOService");
  sSymGRoot       = resolveOrLog(patcher, idx, "_gIOSurfaceRoot");

  if (isKernelPtr(origRootVT) && isKernelPtr(fnLookup)) {
    memcpy(sRootVtable, reinterpret_cast<const void *>(origRootVT), (2 + 0x850 / 8) * sizeof(uintptr_t));
    FillRootFallback<0x850, 0x900>::apply(sRootVtable);
    sRootVtable[2 + 0x870 / 8] = static_cast<uintptr_t>(fnLookup);
    if (fnGenID)  sRootVtable[2 + 0x878 / 8] = static_cast<uintptr_t>(fnGenID);
    if (fnUpdLim) sRootVtable[2 + 0x880 / 8] = static_cast<uintptr_t>(fnUpdLim);
    if (fnDesc)   sRootVtable[2 + 0x888 / 8] = static_cast<uintptr_t>(fnDesc);
    if (fnTermDC) sRootVtable[2 + 0x890 / 8] = static_cast<uintptr_t>(fnTermDC);
    sRootVtableReady = true;

    if (isKernelPtr(fnRootStrt) && *reinterpret_cast<const uint8_t *>(fnRootStrt) == 0x55) {
      patcher.clearError();
      origRootStart = reinterpret_cast<RootStartFn>(
        patcher.routeFunctionLong(fnRootStrt, reinterpret_cast<mach_vm_address_t>(hookedRootStart), true, true));
      sErrRootStart = static_cast<int>(patcher.getError());
      patcher.clearError();
    }
    swapExistingGRoot("patchIOSurface");
  }

  // 2. Extended IOSurface shadow vtable (+0x000..+0x118 copied verbatim, 15 mapped slots)
  auto origSurfVT  = resolveOrLog(patcher, idx, "__ZTV9IOSurface");
  auto fnSurfInit4 = resolveOrLog(patcher, idx, "__ZN9IOSurface4initEP13IOSurfaceRootP4taskP12OSDictionaryPS_");
  auto fnSurfRel   = resolveOrLog(patcher, idx, "__ZNK9IOSurface7releaseEv");
  sErrSurfRel      = isKernelPtr(fnSurfRel) ? 0 : 1;
  auto fnSetPurg   = resolveOrLog(patcher, idx, "__ZN9IOSurface12setPurgeableEjPj");
  auto fnMemDesc   = resolveOrLog(patcher, idx, "__ZNK9IOSurface19getMemoryDescriptorEv");
  auto fnPlaneOff  = resolveOrLog(patcher, idx, "__ZNK9IOSurface14getPlaneOffsetEj");
  auto fnPlaneBPR  = resolveOrLog(patcher, idx, "__ZNK9IOSurface19getPlaneBytesPerRowEj");
  auto fnPlaneBPE  = resolveOrLog(patcher, idx, "__ZNK9IOSurface23getPlaneBytesPerElementEj");
  auto fnPlaneEW   = resolveOrLog(patcher, idx, "__ZNK9IOSurface20getPlaneElementWidthEj");
  auto fnPlaneEH   = resolveOrLog(patcher, idx, "__ZNK9IOSurface21getPlaneElementHeightEj");
  auto fnPlaneW    = resolveOrLog(patcher, idx, "__ZNK9IOSurface13getPlaneWidthEj");
  auto fnPlaneH    = resolveOrLog(patcher, idx, "__ZNK9IOSurface14getPlaneHeightEj");
  auto fnPlaneSz   = resolveOrLog(patcher, idx, "__ZNK9IOSurface12getPlaneSizeEj");
  auto fnDevCache  = resolveOrLog(patcher, idx, "__ZN9IOSurface25deviceCacheForAcceleratorEPvjj");
  auto fnFlushPC   = resolveOrLog(patcher, idx, "__ZN9IOSurface20flushProcessorCachesEv");
  auto fnCopyVal   = resolveOrLog(patcher, idx, "__ZNK9IOSurface9copyValueEPKcPj");
  auto fnProtOpts  = resolveOrLog(patcher, idx, "__ZNK9IOSurface20getProtectionOptionsEv");
  auto fnIsDisp    = resolveOrLog(patcher, idx, "__ZNK9IOSurface13isDisplayableEv");
  auto fnIsCast    = resolveOrLog(patcher, idx, "__ZNK9IOSurface21isPixelCastingAllowedEv");

  origCopyValueCStr = isKernelPtr(fnCopyVal) ? reinterpret_cast<CopyValueCStrFn>(fnCopyVal) : nullptr;
  fnIsDisplayable   = isKernelPtr(fnIsDisp)  ? reinterpret_cast<SurfBoolGetterFn>(fnIsDisp)  : nullptr;
  fnIsPixelCasting  = isKernelPtr(fnIsCast)  ? reinterpret_cast<SurfBoolGetterFn>(fnIsCast)  : nullptr;
  sKeyCreationProps = readCStrSym(patcher, idx, "_kIOSurfaceCreationProperties");
  sKeyIsDisplayable = readCStrSym(patcher, idx, "_kIOSurfaceIsDisplayable");
  sKeyPixelCasting  = readCStrSym(patcher, idx, "_kIOSurfacePixelCastingAllowed");

  sErrSetPurg  = isKernelPtr(fnSetPurg) ? 0 : 1;
  sErrFlushPC  = isKernelPtr(fnFlushPC) ? 0 : 1;
  sErrCopyVal  = origCopyValueCStr ? 0 : 1;
  sErrDispCast = (fnIsDisplayable && fnIsPixelCasting && sKeyCreationProps && sKeyIsDisplayable && sKeyPixelCasting) ? 0 : 1;

  if (isKernelPtr(origSurfVT) && isKernelPtr(fnSurfInit4) && isKernelPtr(fnSurfRel) &&
      *reinterpret_cast<const uint8_t *>(fnSurfInit4) == 0x55) {
    memcpy(sSurfVtable, reinterpret_cast<const void *>(origSurfVT), (2 + 0x120 / 8) * sizeof(uintptr_t));
    FillSurfFallback<0x120, 0x380>::apply(sSurfVtable);
    sSurfVtable[2 + 0x120 / 8] = static_cast<uintptr_t>(fnSurfRel);
    if (fnSetPurg)  sSurfVtable[2 + 0x158 / 8] = static_cast<uintptr_t>(fnSetPurg);
    if (fnMemDesc)  sSurfVtable[2 + 0x170 / 8] = static_cast<uintptr_t>(fnMemDesc);
    if (fnPlaneOff) sSurfVtable[2 + 0x180 / 8] = static_cast<uintptr_t>(fnPlaneOff);
    if (fnPlaneBPR) sSurfVtable[2 + 0x188 / 8] = static_cast<uintptr_t>(fnPlaneBPR);
    if (fnPlaneBPE) sSurfVtable[2 + 0x190 / 8] = static_cast<uintptr_t>(fnPlaneBPE);
    if (fnPlaneEW)  sSurfVtable[2 + 0x198 / 8] = static_cast<uintptr_t>(fnPlaneEW);
    if (fnPlaneEH)  sSurfVtable[2 + 0x1a0 / 8] = static_cast<uintptr_t>(fnPlaneEH);
    if (fnPlaneW)   sSurfVtable[2 + 0x1a8 / 8] = static_cast<uintptr_t>(fnPlaneW);
    if (fnPlaneH)   sSurfVtable[2 + 0x1b0 / 8] = static_cast<uintptr_t>(fnPlaneH);
    if (fnPlaneSz)  sSurfVtable[2 + 0x1b8 / 8] = static_cast<uintptr_t>(fnPlaneSz);
    if (fnDevCache) sSurfVtable[2 + 0x220 / 8] = static_cast<uintptr_t>(fnDevCache);
    if (fnFlushPC)  sSurfVtable[2 + 0x290 / 8] = static_cast<uintptr_t>(fnFlushPC);
    if (origCopyValueCStr) sSurfVtable[2 + 0x300 / 8] = reinterpret_cast<uintptr_t>(&hookedCopyValueCStr);
    if (fnProtOpts) sSurfVtable[2 + 0x318 / 8] = static_cast<uintptr_t>(fnProtOpts);
    sSurfVtableReady = true;

    patcher.clearError();
    origSurfInit4 = reinterpret_cast<SurfInit4Fn>(
      patcher.routeFunctionLong(fnSurfInit4, reinterpret_cast<mach_vm_address_t>(hookedSurfInit4), true, true));
    sErrSurfInit4 = static_cast<int>(patcher.getError());
    patcher.clearError();
  }

  sPatchedIOSurface = true;
  publishStatus();
}

static void patchIOAccel2(KernelPatcher &patcher, size_t) {
  if (sPatchedIOAccel2) return;

  swapExistingGRoot("patchIOAccel2");

  // Patch 1: IOSurface::fPlaneCount (+0xb0 -> +0x98) in IOAccelSharedUserClient2::new_resource
  static const uint8_t findPlane1[] = { 0x8B, 0x88, 0xB0, 0x00, 0x00, 0x00, 0x85, 0xC9, 0x0F, 0x84 };
  static const uint8_t replPlane1[] = { 0x8B, 0x88, 0x98, 0x00, 0x00, 0x00, 0x85, 0xC9, 0x0F, 0x84 };
  KernelPatcher::LookupPatch p1 { &kextList[kIdxIOAccel2], findPlane1, replPlane1, sizeof(findPlane1), 1 };
  patcher.clearError();
  patcher.applyLookupPatch(&p1);
  sErrIoaPlane1 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 2: IOSurface::fPlaneCount (+0xb0 -> +0x98) in IOAccelResource2::initialize+0x1b0
  static const uint8_t findPlane2[] = {
    0x88, 0x83, 0xAC, 0x00, 0x00, 0x00, 0x41, 0x8B, 0x8E, 0xB0, 0x00, 0x00, 0x00, 0x85, 0xC9, 0x74, 0x02
  };
  static const uint8_t replPlane2[] = {
    0x88, 0x83, 0xAC, 0x00, 0x00, 0x00, 0x41, 0x8B, 0x8E, 0x98, 0x00, 0x00, 0x00, 0x85, 0xC9, 0x74, 0x02
  };
  KernelPatcher::LookupPatch p2 { &kextList[kIdxIOAccel2], findPlane2, replPlane2, sizeof(findPlane2), 1 };
  patcher.applyLookupPatch(&p2);
  sErrIoaPlane2 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 3: IOSurface::fSharedRW (+0xc0 -> +0x178) in testIOSurfacePurgeable & unpurge (2 sites)
  static const uint8_t findShared1[] = {
    0x48, 0x8B, 0x40, 0x10, 0x48, 0x8B, 0x80, 0xC0, 0x00, 0x00, 0x00, 0x3B, 0x48, 0x0C
  };
  static const uint8_t replShared1[] = {
    0x48, 0x8B, 0x40, 0x10, 0x48, 0x8B, 0x80, 0x78, 0x01, 0x00, 0x00, 0x3B, 0x48, 0x0C
  };
  KernelPatcher::LookupPatch p3 { &kextList[kIdxIOAccel2], findShared1, replShared1, sizeof(findShared1), 2 };
  patcher.applyLookupPatch(&p3);
  sErrIoaShared1 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 4: IOSurface::fSharedRW (+0xc0 -> +0x178) in setPurgeableIOSurface (2) & unpurge (1) (3 sites)
  static const uint8_t findShared2[] = {
    0x48, 0x8B, 0x48, 0x10, 0x48, 0x8B, 0x89, 0xC0, 0x00, 0x00, 0x00, 0x8B, 0x49, 0x0C
  };
  static const uint8_t replShared2[] = {
    0x48, 0x8B, 0x48, 0x10, 0x48, 0x8B, 0x89, 0x78, 0x01, 0x00, 0x00, 0x8B, 0x49, 0x0C
  };
  KernelPatcher::LookupPatch p4 { &kextList[kIdxIOAccel2], findShared2, replShared2, sizeof(findShared2), 3 };
  patcher.applyLookupPatch(&p4);
  sErrIoaShared2 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 5: IOSurface::fMemoryDescriptor (+0x38 -> +0x30) in IOAccelResource2::dirtyLevel+0x74
  static const uint8_t findMemD1[] = {
    0x49, 0x8B, 0x47, 0x10, 0x48, 0x8B, 0x78, 0x38, 0x48, 0x8B, 0x07, 0x48, 0x8D, 0x55, 0xD4, 0xBE, 0x01, 0x00, 0x00, 0x00
  };
  static const uint8_t replMemD1[] = {
    0x49, 0x8B, 0x47, 0x10, 0x48, 0x8B, 0x78, 0x30, 0x48, 0x8B, 0x07, 0x48, 0x8D, 0x55, 0xD4, 0xBE, 0x01, 0x00, 0x00, 0x00
  };
  KernelPatcher::LookupPatch p5 { &kextList[kIdxIOAccel2], findMemD1, replMemD1, sizeof(findMemD1), 1 };
  patcher.applyLookupPatch(&p5);
  sErrIoaMemD1 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 6: IOSurface::fMemoryDescriptor (+0x38 -> +0x30) in IOAccelResource2::pageoffIfNeeded+0x162
  static const uint8_t findMemD2[] = {
    0x48, 0x8B, 0x40, 0x10, 0x48, 0x8B, 0x78, 0x38, 0x48, 0x8B, 0x07, 0x48, 0x8D, 0x55, 0x90, 0xBE, 0x01, 0x00, 0x00, 0x00
  };
  static const uint8_t replMemD2[] = {
    0x48, 0x8B, 0x40, 0x10, 0x48, 0x8B, 0x78, 0x30, 0x48, 0x8B, 0x07, 0x48, 0x8D, 0x55, 0x90, 0xBE, 0x01, 0x00, 0x00, 0x00
  };
  KernelPatcher::LookupPatch p6 { &kextList[kIdxIOAccel2], findMemD2, replMemD2, sizeof(findMemD2), 1 };
  patcher.applyLookupPatch(&p6);
  sErrIoaMemD2 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 7: IOSurface::fSurfaceID (+0x0c -> +0x10) in IOAccelResource2::dirtyLevel+0x98
  static const uint8_t findSurfID1[] = {
    0x49, 0x8B, 0x47, 0x10, 0x8B, 0x40, 0x0C, 0x89, 0x04, 0x24
  };
  static const uint8_t replSurfID1[] = {
    0x49, 0x8B, 0x47, 0x10, 0x8B, 0x40, 0x10, 0x89, 0x04, 0x24
  };
  KernelPatcher::LookupPatch p7 { &kextList[kIdxIOAccel2], findSurfID1, replSurfID1, sizeof(findSurfID1), 1 };
  patcher.applyLookupPatch(&p7);
  sErrIoaSurfID1 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 8: IOSurface::fSurfaceID (+0x0c -> +0x10) in IOAccelResource2::describeAllocations+0x73
  static const uint8_t findSurfID2[] = {
    0x48, 0x8B, 0x58, 0x10, 0x49, 0x8B, 0xB4, 0x24, 0x80, 0x00, 0x00, 0x00, 0x8B, 0x53, 0x0C
  };
  static const uint8_t replSurfID2[] = {
    0x48, 0x8B, 0x58, 0x10, 0x49, 0x8B, 0xB4, 0x24, 0x80, 0x00, 0x00, 0x00, 0x8B, 0x53, 0x10
  };
  KernelPatcher::LookupPatch p8 { &kextList[kIdxIOAccel2], findSurfID2, replSurfID2, sizeof(findSurfID2), 1 };
  patcher.applyLookupPatch(&p8);
  sErrIoaSurfID2 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 9: IOSurface::fSurfaceID (+0x0c -> +0x10) in IOAccelResource2::describeAllocations+0x8a
  static const uint8_t findSurfID3[] = {
    0x49, 0x8B, 0xB4, 0x24, 0x88, 0x00, 0x00, 0x00, 0x48, 0x85, 0xF6, 0x74, 0x91, 0x8B, 0x53, 0x0C
  };
  static const uint8_t replSurfID3[] = {
    0x49, 0x8B, 0xB4, 0x24, 0x88, 0x00, 0x00, 0x00, 0x48, 0x85, 0xF6, 0x74, 0x91, 0x8B, 0x53, 0x10
  };
  KernelPatcher::LookupPatch p9 { &kextList[kIdxIOAccel2], findSurfID3, replSurfID3, sizeof(findSurfID3), 1 };
  patcher.applyLookupPatch(&p9);
  sErrIoaSurfID3 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 10: IOSurface::fClientRetainCount (+0x32c -> +0x3b8) in IOGraphicsAccelerator2::deviceCacheControl+0x17f
  static const uint8_t findCacheCtrl[] = {
    0x48, 0x8B, 0x43, 0x10, 0x83, 0xB8, 0x2C, 0x03, 0x00, 0x00, 0x00, 0x74, 0x16
  };
  static const uint8_t replCacheCtrl[] = {
    0x48, 0x8B, 0x43, 0x10, 0x83, 0xB8, 0xB8, 0x03, 0x00, 0x00, 0x00, 0x74, 0x16
  };
  KernelPatcher::LookupPatch p10 { &kextList[kIdxIOAccel2], findCacheCtrl, replCacheCtrl, sizeof(findCacheCtrl), 1 };
  patcher.applyLookupPatch(&p10);
  sErrIoaCacheCtrl = static_cast<int>(patcher.getError());
  patcher.clearError();

  registerSysctls();
  sPatchedIOAccel2 = true;
  publishStatus();
}

static void patchAMD3000(KernelPatcher &patcher, size_t) {
  if (sPatchedAMD3000) return;

  // Patch 1: AMDRadeonX3000_AMDAccelResource::initIOSurface+0x044 (mov r14d, [r12+0xb0] -> +0x98)
  static const uint8_t findAmd1[] = {
    0x4C, 0x8B, 0x60, 0x10, 0x45, 0x8B, 0xB4, 0x24, 0xB0, 0x00, 0x00, 0x00, 0xBF, 0x9C
  };
  static const uint8_t replAmd1[] = {
    0x4C, 0x8B, 0x60, 0x10, 0x45, 0x8B, 0xB4, 0x24, 0x98, 0x00, 0x00, 0x00, 0xBF, 0x9C
  };
  KernelPatcher::LookupPatch a1 { &kextList[kIdxAMD3000], findAmd1, replAmd1, sizeof(findAmd1), 1 };
  patcher.clearError();
  patcher.applyLookupPatch(&a1);
  sErrAmd1 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 2: AMDRadeonX3000_AMDAccelResource::initIOSurface+0x5c3 (cmp dword ptr [rbx+0xb0], 0 -> +0x98)
  static const uint8_t findAmd2[] = {
    0x89, 0x45, 0xCC, 0x83, 0xBB, 0xB0, 0x00, 0x00, 0x00, 0x00, 0x4C, 0x89, 0x65, 0x90
  };
  static const uint8_t replAmd2[] = {
    0x89, 0x45, 0xCC, 0x83, 0xBB, 0x98, 0x00, 0x00, 0x00, 0x00, 0x4C, 0x89, 0x65, 0x90
  };
  KernelPatcher::LookupPatch a2 { &kextList[kIdxAMD3000], findAmd2, replAmd2, sizeof(findAmd2), 1 };
  patcher.applyLookupPatch(&a2);
  sErrAmd2 = static_cast<int>(patcher.getError());
  patcher.clearError();

  sPatchedAMD3000 = true;
  publishStatus();
}

static void patchHD3000(KernelPatcher &patcher, size_t) {
  if (sPatchedHD3000) return;

  swapExistingGRoot("patchHD3000");

  // Patch 1: IOSurface::fMemoryDescriptor (+0x38 -> +0x30) in IOIntelAccelerator::pageoffDirtyTexture+0x39
  static const uint8_t findHdMemD1[] = {
    0x48, 0x8B, 0x40, 0x10, 0x48, 0x8B, 0x78, 0x38
  };
  static const uint8_t replHdMemD1[] = {
    0x48, 0x8B, 0x40, 0x10, 0x48, 0x8B, 0x78, 0x30
  };
  KernelPatcher::LookupPatch h1 { &kextList[kIdxHD3000], findHdMemD1, replHdMemD1, sizeof(findHdMemD1), 1 };
  patcher.clearError();
  patcher.applyLookupPatch(&h1);
  sErrHdMemD1 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 2: IOSurface::fMemoryDescriptor (+0x38 -> +0x30) in IOGen575GraphicsClient::dirtyTexture+0x68
  static const uint8_t findHdMemD2[] = {
    0x49, 0x8B, 0x44, 0x24, 0x10, 0x48, 0x8B, 0x78, 0x38
  };
  static const uint8_t replHdMemD2[] = {
    0x49, 0x8B, 0x44, 0x24, 0x10, 0x48, 0x8B, 0x78, 0x30
  };
  KernelPatcher::LookupPatch h2 { &kextList[kIdxHD3000], findHdMemD2, replHdMemD2, sizeof(findHdMemD2), 1 };
  patcher.applyLookupPatch(&h2);
  sErrHdMemD2 = static_cast<int>(patcher.getError());
  patcher.clearError();

  // Patch 3: IOSurface::fPlaneCount (+0xb0 -> +0x98) in Gen575Shared::initializeTexture+0x7a
  static const uint8_t findHdPlane1[] = {
    0x4C, 0x8B, 0x78, 0x10, 0x41, 0x8B, 0x87, 0xB0, 0x00, 0x00, 0x00
  };
  static const uint8_t replHdPlane1[] = {
    0x4C, 0x8B, 0x78, 0x10, 0x41, 0x8B, 0x87, 0x98, 0x00, 0x00, 0x00
  };
  KernelPatcher::LookupPatch h3 { &kextList[kIdxHD3000], findHdPlane1, replHdPlane1, sizeof(findHdPlane1), 1 };
  patcher.applyLookupPatch(&h3);
  sErrHdPlane1 = static_cast<int>(patcher.getError());
  patcher.clearError();

  sPatchedHD3000 = true;
  publishStatus();
}

static void onKextLoad(void *, KernelPatcher &patcher, size_t index, mach_vm_address_t, size_t) {
  if (kextList[kIdxIOSurface].loadIndex == index) {
    patchIOSurface(patcher, index);
  } else if (kextList[kIdxIOAccel2].loadIndex == index) {
    patchIOAccel2(patcher, index);
  } else if (kextList[kIdxAMD3000].loadIndex == index) {
    patchAMD3000(patcher, index);
  } else if (kextList[kIdxHD3000].loadIndex == index) {
    patchHD3000(patcher, index);
  }
}

static const char *bootargOff[]   { "-nmacceloff" };
static const char *bootargDebug[] { "-nmacceldbg" };
static const char *bootargBeta[]  { "-nmaccelbeta" };

PluginConfiguration ADDPR(config) {
  xStringify(PRODUCT_NAME),
  parseModuleVersion(xStringify(MODULE_VERSION)),
  LiluAPI::AllowNormal | LiluAPI::AllowInstallerRecovery | LiluAPI::AllowSafeMode,
  bootargOff,   arrsize(bootargOff),
  bootargDebug, arrsize(bootargDebug),
  bootargBeta,  arrsize(bootargBeta),
  KernelVersion::Monterey,
  static_cast<KernelVersion>(30),
  []() {
    IOLog("nonmetal-accel: NonMetalAccelFix v1.0.9 starting\n");
    publishStatus();
    lilu.onKextLoadForce(kextList, arrsize(kextList), onKextLoad, nullptr);
  }
};
