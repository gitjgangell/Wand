#include <sdbus-c++/sdbus-c++.h>
#include <iostream>
#include <thread>
#include <chrono>

int main() {
    // Connect to the system bus
    auto connection = sdbus::createSystemBusConnection();

    // Create a proxy for the BlueZ adapter (hci0)
    auto adapter = sdbus::createProxy(*connection, "org.bluez", "/org/bluez/hci0");

    // Start discovery
    try {
        adapter->callMethod("StartDiscovery").onInterface("org.bluez.Adapter1");
        std::cout << "Started BLE discovery..." << std::endl;
    } catch (const sdbus::Error& e) {
        std::cerr << "Failed to start discovery: " << e.what() << std::endl;
        return 1;
    }

    // Listen for InterfacesAdded signals to find new devices
    auto objectManager = sdbus::createProxy(*connection, "org.bluez", "/");
    objectManager->uponSignal("InterfacesAdded")
        .onInterface("org.freedesktop.DBus.ObjectManager")
        .call([](const sdbus::ObjectPath& objectPath, const std::map<std::string, std::map<std::string, sdbus::Variant>>& interfaces) {
            if (interfaces.count("org.bluez.Device1")) {
                std::cout << "Found device: " << objectPath << std::endl;
            }
        });
    objectManager->finishRegistration();

    // Run for 10 seconds to allow device discovery
    std::this_thread::sleep_for(std::chrono::seconds(10));

    // Stop discovery
    try {
        adapter->callMethod("StopDiscovery").onInterface("org.bluez.Adapter1");
        std::cout << "Stopped BLE discovery." << std::endl;
    } catch (const sdbus::Error& e) {
        std::cerr << "Failed to stop discovery: " << e.what() << std::endl;
    }

    return 0;
}
