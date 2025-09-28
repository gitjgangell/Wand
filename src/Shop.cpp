
#include <sdbus-c++/sdbus-c++.h>
#include <iostream>
#include <thread>
#include <chrono>

namespace kano {

Shop::Shop(bool debug) : debug_(debug) {
    // Nothing needed for now
}

Shop::~Shop() {
    // Nothing needed for now
}

std::vector<Wand> Shop::scan(const std::string& name, const std::string& prefix, const std::string& mac, float timeout, bool connect) {
    std::vector<Wand> foundWands;
    try {
        // Connect to the system bus
        auto connection = sdbus::createSystemBusConnection();

        // Create a proxy for the BlueZ adapter (hci0)
        auto adapter = sdbus::createProxy(*connection, "org.bluez", "/org/bluez/hci0");

        // Start discovery
        adapter->callMethod("StartDiscovery").onInterface("org.bluez.Adapter1");
        if (debug_) std::cout << "Started BLE discovery..." << std::endl;

        // Listen for InterfacesAdded signals to find new devices
        auto objectManager = sdbus::createProxy(*connection, "org.bluez", "/");
        objectManager->uponSignal("InterfacesAdded")
            .onInterface("org.freedesktop.DBus.ObjectManager")
            .call([&](const sdbus::ObjectPath& objectPath, const std::map<std::string, std::map<std::string, sdbus::Variant>>& interfaces) {
                if (interfaces.count("org.bluez.Device1")) {
                    // Optionally filter by name/prefix/mac here using properties
                    if (debug_) std::cout << "Found device: " << objectPath << std::endl;
                    // TODO: Query device properties and match name/prefix/mac
                    // If matches, create a Wand and add to foundWands
                }
            });
        objectManager->finishRegistration();

        // Run for timeout seconds to allow device discovery
        std::this_thread::sleep_for(std::chrono::milliseconds(static_cast<int>(timeout * 1000)));

        // Stop discovery
        adapter->callMethod("StopDiscovery").onInterface("org.bluez.Adapter1");
        if (debug_) std::cout << "Stopped BLE discovery." << std::endl;
    } catch (const sdbus::Error& e) {
        std::cerr << "BlueZ D-Bus error: " << e.what() << std::endl;
    }
    return foundWands;
}

void Shop::discoverAll() {
    // Not needed for D-Bus version
}

} // namespace kano
