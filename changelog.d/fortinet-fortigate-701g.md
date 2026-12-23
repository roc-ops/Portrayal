### Added
- The maker Fortinet (`fortinet` in `spec/schemas/vendors.yaml`, hardware and software) and its first device,
  `fortinet/fortigate-701g` (FortiGate 701G, FG-701G): a fixed 1RU firewall with eight 5G RJ45 ports, 16 Gigabit
  SFP, four 10G SFP+ and four 25G SFP28 slots, HA, management, console and two USB ports. The front and the rear are
  measured off the data sheet's vector drawings, and the lid, the underside and the sides off the FCC photographs.
  Its `interfaces:` carry the FortiOS port names.
- `fortinet/signed-firmware-switch@1` (1.0.0), the switch on its front that decides whether unsigned firmware can load.
- DCIM device type `FortiGate 701G` in the NetBox and Nautobot exports, 1U.
