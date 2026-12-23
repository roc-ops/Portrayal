### Fixed
- The NetBox and Nautobot exports type a 5GBASE-T copper port as `5gbase-t`.
  A device's 5G jack used to be left out of both exports, and a card's was
  typed `1000base-t`. No committed export changes.
