#!/bin/bash
set -e

echo "Removing open 'Anywhere' rules..."
sudo ufw delete allow 22
sudo ufw delete allow 3000/tcp
sudo ufw delete allow 53/tcp
sudo ufw delete allow 53/udp
sudo ufw delete allow 80/tcp
sudo ufw delete allow 443/tcp

echo "Adding Tailscale-only rules..."
sudo ufw allow in on tailscale0 to any port 22 proto tcp
sudo ufw allow in on tailscale0 to any port 3000 proto tcp
sudo ufw allow in on tailscale0 to any port 53 proto tcp
sudo ufw allow in on tailscale0 to any port 53 proto udp
sudo ufw allow in on tailscale0 to any port 80 proto tcp
sudo ufw allow in on tailscale0 to any port 443 proto tcp

echo "Adding LAN fallback rules (so home devices still work without Tailscale)..."
sudo ufw allow from 192.168.1.0/24 to any port 22 proto tcp
sudo ufw allow from 192.168.1.0/24 to any port 3000 proto tcp
sudo ufw allow from 192.168.1.0/24 to any port 53 proto tcp
sudo ufw allow from 192.168.1.0/24 to any port 53 proto udp
sudo ufw allow from 192.168.1.0/24 to any port 80 proto tcp
sudo ufw allow from 192.168.1.0/24 to any port 443 proto tcp

echo "Done. New rules:"
sudo ufw status verbose
