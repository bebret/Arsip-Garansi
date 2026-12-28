#!/usr/bin/env bash
# Bootstrap server AWS EC2 (Ubuntu 24.04) untuk Arsip Garansi.
# Jalankan sekali di server: bash scripts/setup_ec2.sh
set -euo pipefail

echo "==> Update paket dasar"
sudo apt-get update -y
sudo apt-get install -y ca-certificates curl git

if ! command -v docker >/dev/null 2>&1; then
  echo "==> Install Docker Engine + Compose plugin"
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
else
  echo "==> Docker sudah terpasang"
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "==> Install docker-compose-plugin"
  sudo apt-get install -y docker-compose-plugin
fi

if ! swapon --show | grep -q .; then
  echo "==> Tambah swap 2 GB (bantu build model embedding)"
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
else
  echo "==> Swap sudah ada"
fi

echo
echo "SELESAI. Penting: logout lalu login lagi (atau jalankan 'newgrp docker')"
echo "supaya user $USER bisa menjalankan docker tanpa sudo."
