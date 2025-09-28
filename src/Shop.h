#ifndef SHOP_H
#define SHOP_H

#include <vector>
#include <string>
#include "Wand.h"

namespace kano {

class Shop {
public:
    Shop(bool debug = false);
    ~Shop();

    // Scan for wands
    std::vector<Wand> scan(const std::string& name = "", const std::string& prefix = "Kano-Wand", const std::string& mac = "", float timeout = 3.0, bool connect = false);

    // Platform-specific: stubbed for now
    void discoverAll();

private:
    bool debug_;
    std::vector<Wand> wands_;
    // ... platform-specific Bluetooth state ...
};

} // namespace kano

#endif // SHOP_H
