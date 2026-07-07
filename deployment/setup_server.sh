#!/bin/bash
set -e  # Exit on error

echo "Starting Deployment..."

# 1. Install System Dependencies
echo "Installing system packages..."
sudo apt update
sudo apt install -y python3-pip python3-venv nginx nodejs npm unzip

# 2. Prepare Directories
# (Skipped auto-unzip to avoid overwriting running script)
echo "Target Directory: /var/www/GuankuLLM"

# 3. Setup Backend
echo "Setting up Backend..."
cd /var/www/GuankuLLM/backend

# Fix uploads directory: Symlink root uploads to backend uploads to match working directory expectation
if [ ! -d "uploads" ]; then
    echo "Linking uploads directory..."
    ln -s /var/www/GuankuLLM/uploads uploads
fi

if [ ! -d ".venv" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv .venv
fi

echo "Installing Python dependencies..."
# Upgrade pip to avoid errors
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -r requirements.txt

# 4. Setup Frontend
echo "Setting up Frontend..."
cd /var/www/GuankuLLM/frontend

if [ -d "dist" ] && [ "$(ls -A dist)" ]; then
    echo "Frontend build 'dist' directory found. Skipping build."
else
    echo "Installing Node.js dependencies..."
    npm install
    echo "Building Frontend..."
    npm run build
fi

# 5. Configure Nginx
echo "Configuring Nginx with Self-Signed SSL..."

# Generate Self-Signed Certificate
sudo mkdir -p /etc/nginx/ssl
if [ ! -f /etc/nginx/ssl/selfsigned.crt ]; then
    echo "Generating SSL Certificate..."
    sudo openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
        -keyout /etc/nginx/ssl/selfsigned.key \
        -out /etc/nginx/ssl/selfsigned.crt \
        -subj "/C=CN/ST=Beijing/L=Beijing/O=Guanku/OU=IT/CN=113.44.113.199"
fi

sudo cp /var/www/GuankuLLM/deployment/nginx.conf /etc/nginx/sites-available/guankullm
# Link if not exists
if [ ! -L /etc/nginx/sites-enabled/guankullm ]; then
    sudo ln -s /etc/nginx/sites-available/guankullm /etc/nginx/sites-enabled/
fi
# Remove default site if exists
if [ -f /etc/nginx/sites-enabled/default ]; then
    sudo rm /etc/nginx/sites-enabled/default
fi
sudo nginx -t
sudo systemctl restart nginx

# 6. Configure Systemd Service
echo "Configuring Backend Service..."
sudo cp /var/www/GuankuLLM/deployment/guanku_backend.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable guanku_backend
sudo systemctl restart guanku_backend

echo "------------------------------------------------"
echo "Deployment Finished Successfully!"
echo "Your site should be live at http://113.44.113.199"
echo "------------------------------------------------"
