// Interposes MTActuatorGetSystemActuationsEnabled inside WindowServer on MacBookPro16,1 (26B131).
//
// During WindowServer startup, HSTouchHIDService.plugin's -[TrackpadActuatorStage _openActuatorDevice]
// calls MTActuatorGetSystemActuationsEnabled, which synchronously invokes io_hideventsystem_open against
// WindowServer's own not-yet-servicing HID event system port and deadlocks startup. Returning 1 inside
// WindowServer (__SLSERVER,__slserver) keeps Force Touch haptics active without blocking on IOHIDEventSystem.
#include <mach-o/getsect.h>
#include <os/log.h>
#include <stdatomic.h>
#include <stdbool.h>

extern int MTActuatorGetSystemActuationsEnabled(void *a0, void *a1, void *a2);

static atomic_bool logged = false;

static int hao_MTActuatorGetSystemActuationsEnabled(void *a0, void *a1, void *a2)
{
    if (!getsectbyname("__SLSERVER", "__slserver")) {
        return MTActuatorGetSystemActuationsEnabled(a0, a1, a2);
    }
    if (!atomic_exchange(&logged, true)) {
        os_log(OS_LOG_DEFAULT,
               "mbp161-actuator-stub: bypassing blocking MTActuatorGetSystemActuationsEnabled in WindowServer -> 1");
    }
    return 1;
}

__attribute__((used, section("__DATA,__interpose")))
static const struct {
    const void *replacement;
    const void *original;
} interpose_actuator[] = {
    {
        (const void *)hao_MTActuatorGetSystemActuationsEnabled,
        (const void *)MTActuatorGetSystemActuationsEnabled,
    },
};
