#!/usr/bin/env bash
# Configure 4GB swap on Raspberry Pi for stable LLM inference
set -euo pipefail

echo "Configuring 4GB swap for PaiClawMini..."

if [[ $EUID -ne 0 ]]; then
    echo "Run with sudo: sudo bash scripts/setup_swap.sh"
    exit 1
fi

# Stop current swap
dphys-swapfile swapoff 2>/dev/null || true

# Configure
sed -i 's/^CONF_SWAPSIZE=.*/CONF_SWAPSIZE=4096/' /etc/dphys-swapfile
sed -i 's/^CONF_MAXSWAP=.*/CONF_MAXSWAP=4096/' /etc/dphys-swapfile

# If lines don't exist, add them
grep -q "^CONF_SWAPSIZE=" /etc/dphys-swapfile || echo "CONF_SWAPSIZE=4096" >> /etc/dphys-swapfile
grep -q "^CONF_MAXSWAP=" /etc/dphys-swapfile || echo "CONF_MAXSWAP=4096" >> /etc/dphys-swapfile

# Apply
dphys-swapfile setup
dphys-swapfile swapon

SWAP_MB=$(free -m | awk '/Swap:/{print $2}')
echo "Swap configured: ${SWAP_MB}MB"
echo "Done."
