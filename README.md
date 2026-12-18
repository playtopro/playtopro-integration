# Playtopro Home Assistant Integration

A custom **Home Assistant integration** for **Playtopro / Lichen Play** devices, a WiFi enabled 8 zone sprinkler controller.

This integration allows Home Assistant to automatically discover, configure, and control Playtopro devices on your local network using **mDNS (Zeroconf)**. It is distributed as a **custom repository via HACS**.

The integration also includes a custom UI card for best user experience.

---

## ✨ Features

- ✅ **Automatic device discovery** using Zeroconf (mDNS)
- ✅ **Guided setup** via the Home Assistant config flow
- ✅ **Manual setup** option if discovery is unavailable
- ✅ **Options flow** to update connection details (host/port)
- ✅ **WiFi configuration** to move the device to a different network
- ✅ **Eco mode factor**: view and set the share of scheduled run time used in eco mode (also on the card: tap the percentage in the Eco Mode row)

---

## 📦 Installation (HACS – Custom Repository)

### 1. Add the repository to HACS

1. Open **Home Assistant → HACS**
2. Click the **⋮ (three dots)** in the top‑right corner
3. Select **Custom repositories**
4. Add the repository:
    - **Repository:** `https://github.com/playtopro/playtopro-integration`
    - **Category:** `Integration`
5. Click **Add**

### 2. Install the integration

1. In HACS, search for **Playtopro**
2. Click **Install**
3. Restart Home Assistant when prompted

---

## 🔧 Configuration

### Automatic Discovery (Recommended)

If your Playtopro device is on the same network, it can be discovered automatically.

**Before starting:**

- Ensure the device is in **setup mode**
- The **mode LED must be flashing**
- To enter setup mode:
    1. Press and hold the **Mode** button for **2 seconds**
    2. Release the button
    3. The device will reboot into setup mode

**Add the device in Home Assistant:**

1. Go to **Settings → Devices & Services**
2. A notification will appear: **“Discovered Playtopro device”**
3. Click **Add**
4. Review the detected details and confirm

The device will be added automatically.

**After setup is complete:**

- Exit setup mode by pressing and holding the **Mode** button for **2 seconds**
- Release the button and allow the device to reboot
- The mode LED will remain **on**, indicating normal operation


**Add the Playtopro Card to Your Dashboard:**

The integration includes a custom Lovelace card. Home Assistant registers it automatically.

To add it to a dashboard:

Go to Overview

Click ⋮ → Edit dashboard

Click Add card

Select By Card

Search for Playtopro

Select Playtopro Device Card

Choose your Playtopro device from the drop down and click save

That’s it — the card will appear and update automatically.

---

### Manual Setup

If automatic discovery does not work, you can add the device manually:

1. Go to **Settings → Devices & Services**
2. Click **Add Integration**
3. Search for **Playtopro**
4. Enter the following details:
    - **Host** – Device IP address
    - **Port** – Device port
    - **Serial number** – Printed on the device label
5. Complete the setup wizard

---

## ⚙️ Options

Go to **Settings → Devices & Services**, find **Playtopro** and click **Configure**. You can then choose:

- **Connection details** – host and port
- **WiFi network** – the network the device joins

### Connection details

After initial setup, Zeroconf will automatically update the device IP address if it changes.

You can also update the connection details manually:

1. Click **Configure** → **Connection details**
2. Update:
    - **Host**
    - **Port**

All changes are validated before being applied.

### WiFi network

You can move the device to a different WiFi network without using the cloud app:

1. Click **Configure** → **WiFi network**
2. The **Network name (SSID)** is prefilled with the network the device is currently using
3. Enter the new **Network name (SSID)** and **Network key**
4. Submit

> ⚠️ **Read this before changing the WiFi network.**
>
> The device saves the details, then disconnects and reconnects using them. It will be
> offline for a few seconds, and **if the details are wrong it will not come back** —
> recovering from that needs physical access to the device.
>
> Double-check the network name and key before submitting, and make sure the new network
> is in range of the device.

Notes:

- The network name must be 1–31 characters, and the key at most 31 characters. These are the
  limits of the device's own storage, so a longer WPA2 passphrase cannot be used.
- Leave the **Network key** empty for an open network.
- Home Assistant **does not store the network key**. The device only accepts it, never reports
  it back, so the field is empty each time the form is opened.
- After the device reconnects it may have a different IP address. Zeroconf picks this up
  automatically, so no further action is normally needed.
- If Home Assistant and the device end up on different networks, they will no longer be able to
  reach each other.

### WiFi network from an action

The same change is available as the `playtopro.set_wifi` action, for scripts or **Developer tools → Actions**:

```yaml
action: playtopro.set_wifi
data:
  config_entry_id: <the device's config entry>
  ssid: MyNetwork
  password: my-network-key
```

The warning above applies here too: wrong details take the device off the network.

---

## 🧠 How It Works

- Devices are identified by their **serial number**
- Zeroconf discovery keeps the IP address up to date automatically
- Each physical device maps to a **single Home Assistant device**
- All entities are grouped under the correct device

---

## 🌐 Network Requirements

- The Playtopro device and Home Assistant must be on the **same local network** for Zeroconf discovery
- **Remote access** is possible with appropriate NAT and port‑forwarding configuration

---

## 🌍 Translations

This integration supports Home Assistant’s translation system.

- English translations are provided

---

## 📄 License

This project is licensed under the terms of the **MIT License**.

---

## 🌐 Additional Information

For more information about Playtopro products, features, and official documentation, please visit:

- **Playtopro Official Website:** https://www.playtopro.com/

You may find product overviews, specifications, firmware details, and general support resources there.

---

## 🤝 Support & Contributions

- Issues and feature requests are welcome via **GitHub Issues**
- Pull requests are welcome

Repository:
https://github.com/playtopro/playtopro-integration

---

## ✅ Status

✅ Actively developed
✅ Compatible with modern Home Assistant releases
✅ HACS‑friendly and suited for custom repository usage
