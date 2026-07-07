#!/bin/bash
set -e  # Exit on error

echo "Starting Deployment (CentOS/Alibaba Cloud Linux)..."

# 1. Install System Dependencies
echo "Installing system packages..."
# Use yum/dnf for CentOS/Alibaba Cloud Linux
sudo yum update -y

# Attempt to install Python 3.9 or 3.8 because DashScope requires Python >= 3.7
# CentOS 7 default python3 is 3.6 which is too old.
echo "Installing Python 3.9/3.8..."
if ! sudo yum install -y python39; then
    echo "Python 3.9 install failed, trying Python 3.8..."
    if ! sudo yum install -y python38; then
        echo "Python 3.8 install failed, falling back to default python3 (check version manually)..."
        sudo yum install -y python3
    fi
fi

# Install development tools for compiling Python modules (like bcrypt)
sudo yum install -y gcc python3-devel nginx nodejs npm git unzip

# 2. Prepare Directories
# (Skipped auto-unzip to avoid overwriting running script)
TARGET_DIR="/var/www/GuankuLLM"
echo "Target Directory: $TARGET_DIR"

# 3. Setup Backend
echo "Setting up Backend..."
cd /var/www/GuankuLLM/backend

# Fix uploads directory: Symlink root uploads to backend uploads to match working directory expectation
if [ ! -d "uploads" ]; then
    echo "Linking uploads directory..."
    ln -s /var/www/GuankuLLM/uploads uploads
fi

# Determine Python Executable
if command -v python3.9 &> /dev/null; then
    PY_CMD=python3.9
elif command -v python3.8 &> /dev/null; then
    PY_CMD=python3.8
else
    PY_CMD=python3
fi
echo "Using Python command: $PY_CMD"
$PY_CMD --version

if [ ! -d ".venv" ]; then
    echo "Creating Python virtual environment..."
    $PY_CMD -m venv .venv
fi

echo "Installing Python dependencies..."
# Upgrade pip to avoid errors
./.venv/bin/pip install --upgrade pip -i https://mirrors.aliyun.com/pypi/simple/
./.venv/bin/pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# 4. Setup Frontend
echo "Setting up Frontend..."
cd /var/www/GuankuLLM/frontend

if [ -d "dist" ] && [ "$(ls -A dist)" ]; then
    echo "Frontend build 'dist' directory found. Skipping build."
else
    # Check if npm is installed, if not, install via nodejs (older centos repos might be tricky)
    if ! command -v npm &> /dev/null; then
        echo "npm not found, trying to install nodejs explicitly..."
        sudo yum install -y nodejs
    fi

    echo "Installing Node.js dependencies..."
    # Mirror for faster install in China (optional but recommended)
    npm config set registry https://registry.npmmirror.com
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

# CentOS usually uses /etc/nginx/conf.d/ for configs
# We need to make sure our config is included.
sudo cp /var/www/GuankuLLM/deployment/nginx.conf /etc/nginx/conf.d/guankullm.conf

# Rename default config to avoid conflict (if exists)
if [ -f /etc/nginx/conf.d/default.conf ]; then
    sudo mv /etc/nginx/conf.d/default.conf /etc/nginx/conf.d/default.conf.bak
    echo "Disabled default nginx site."
fi

sudo nginx -t
sudo systemctl enable nginx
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
