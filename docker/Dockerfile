FROM ubuntu:latest

ENV DEBIAN_FRONTEND=noninteractive
# Install build-essential for g++, and clean up
RUN apt-get update && \
    apt-get install -y build-essential bluez bluetooth libbluetooth-dev libsdbus-c++-dev pkg-config cmake && \
    rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

COPY start.sh .

RUN chmod +x start.sh

# Default command: run the executable
CMD ["./start.sh"]