# ZTE F6746G Router for Home Assistant

Local integration for the **ZTE ZXHN F6746G**, the Wi-Fi 7 router supplied by WINDTRE in Italy.
*Istruzioni in italiano [più sotto](#italiano).*

Unofficial project, not affiliated with ZTE or WINDTRE.

[![Open in the Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Fasor2K&repository=ha-zte-f6746g&category=integration)

## What you get

- **Internet:** connection state, external IP, connected since, download and upload rate, total traffic
- **Router:** CPU, memory, last boot, WAN port state and speed, firmware version
- **Wi-Fi:** 2.4 and 5 GHz state, channel and channel width, guest network state
- **USB disk:** connected, free space, used percentage
- **Phone lines:** registered or not (numbers are never stored)
- **Devices:** how many are connected, over Wi-Fi and by cable
- **Presence:** one `device_tracker` per device, disabled until you enable the ones you need
- **Guest network:** a switch to turn it on and off
- **Restart:** a button to restart the router

It changes a router setting only when you use the switch or the button.

## Tested with

| Model | Hardware | Firmware |
|---|---|---|
| ZXHN F6746G (WINDTRE) | V3.0 | V3.0.10P2N11 |

Other ZTE models: see [zte_tracker](https://github.com/juacas/zte_tracker).

## Installation

1. **Settings > Marketplace > Add from link**, enter `https://github.com/Fasor2K/ha-zte-f6746g` and install. A GitHub connection is needed.
2. Log out of the router's web page.
3. **Settings > Devices & services > Add integration > ZTE F6746G Router**, then enter the router's address, username and password.

## Good to know

- The router locks logins after three wrong passwords. The integration tries once, then stops and asks for the new credentials.
- Each update is a short session: log in, read, log out. While you use the router's web page, the last values are kept for 10 minutes.
- The guest network switch acts on both bands. The state shown is always read back from the router. Devices may lose Wi-Fi for a few seconds.
- Restarting the router cuts Internet and the local network for a few minutes, and disconnects a USB disk attached to it.
- Commands do not work while someone is logged in to the router's web page.
- The update interval (60 s) and the delay before a device is away (180 s) are in the integration's options.
- The router's certificate is self-signed, so it cannot be verified. Use the integration only on your own network.
- A firmware update from the operator may break it. Please open an issue with your firmware version, without passwords, MAC addresses or IP addresses.

## Italiano

Integrazione locale per il router Wi-Fi 7 di WINDTRE (ZTE ZXHN F6746G).

1. **Impostazioni > Marketplace > Aggiungi da link**, inserisci `https://github.com/Fasor2K/ha-zte-f6746g` e installa. Serve il collegamento a GitHub.
2. Fai Logout dalla pagina web del router.
3. **Impostazioni > Dispositivi e servizi > Aggiungi integrazione > ZTE F6746G Router** e inserisci indirizzo, utente e password.

I dispositivi collegati sono creati disattivati: attiva solo quelli che ti servono per la presenza.
L'interruttore della rete ospiti agisce su entrambe le bande. Il pulsante di riavvio interrompe Internet e rete locale per qualche minuto e scollega l'eventuale disco USB.
I comandi non funzionano mentre qualcuno usa la pagina web del router.
Dopo tre password errate il router blocca il login: l'integrazione fa un solo tentativo e poi ti richiede le credenziali.

## License

MIT
