FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git cmake build-essential libncurses-dev libpcap-dev libssl-dev libpugixml-dev python3 \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 https://github.com/SIPp/sipp.git /src \
    && cd /src \
    && cmake -B build -DUSE_PCAP=1 -DUSE_SSL=1 -DUSE_GSL=0 -DUSE_SCTP=0 \
    && cmake --build build -j2 \
    && install -m 0755 build/sipp /usr/local/bin/sipp \
    && sipp -v 2>&1 | head -4
WORKDIR /work
ENTRYPOINT ["/bin/bash"]
