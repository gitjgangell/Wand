#ifndef WAND_H
#define WAND_H

#include <string>
#include <map>
#include <vector>
#include <functional>
#include <cstdint>

// Enum classes for UUIDs and patterns
namespace kano {

enum class InfoUUID {
    SERVICE,
    ORGANIZATION_CHAR,
    SOFTWARE_CHAR,
    HARDWARE_CHAR
};

enum class IOUUID {
    SERVICE,
    BATTERY_CHAR,
    USER_BUTTON_CHAR,
    VIBRATOR_CHAR,
    LED_CHAR,
    KEEP_ALIVE_CHAR
};

enum class SensorUUID {
    SERVICE,
    TEMP_CHAR,
    QUATERNIONS_CHAR,
    MAGN_CALIBRATE_CHAR,
    QUATERNIONS_RESET_CHAR
};

enum class Pattern {
    REGULAR = 1,
    SHORT = 2,
    BURST = 3,
    LONG = 4,
    SHORT_LONG = 5,
    SHORT_SHORT = 6,
    BIG_PAUSE = 7
};

class Wand {
public:
    Wand(/* platform-specific peripheral object, e.g., BlueZ device */);
    ~Wand();

    // Discovery
    void discoverAll();

    // Reads
    void getOrganization();
    void getSoftwareVersion();
    void getHardwareVersion();
    void getBattery();
    void getButton();
    void getTemperature();

    // Control
    void keepAlive();
    void vibrate(Pattern pattern = Pattern::REGULAR);
    void setLED(const std::string& color, bool on = true);
    void resetPosition();

    // Subscription (callbacks)
    using PositionCallback = std::function<void(int, int, int, int)>;
    using ButtonCallback = std::function<void(bool)>;
    using TempCallback = std::function<void(int)>;
    using BatteryCallback = std::function<void(int)>;

    void onPosition(PositionCallback cb);
    void onButton(ButtonCallback cb);
    void onTemperature(TempCallback cb);
    void onBattery(BatteryCallback cb);

    // Unsubscribe (by callback id or all)
    void offPosition();
    void offButton();
    void offTemperature();
    void offBattery();

    // Platform-specific: stubbed for now
    void subscribePosition();
    void subscribeButton();
    void subscribeTemperature();
    void subscribeBattery();
    void unsubscribePosition();
    void unsubscribeButton();
    void unsubscribeTemperature();
    void unsubscribeBattery();

private:
    // Internal helpers and state
    // ...
};

} // namespace kano

#endif // WAND_H
