FROM golang:1.25-bookworm AS collector
ARG GOFLOW2_VERSION=v2.2.7
RUN CGO_ENABLED=0 GOBIN=/out go install "github.com/netsampler/goflow2/v2/cmd/goflow2@${GOFLOW2_VERSION}"

FROM debian:bookworm-slim
LABEL org.opencontainers.image.source="https://github.com/jhtrott/goflow2-ntopng-bridge"
RUN apt-get update && apt-get install -y --no-install-recommends netbase python3 python3-zmq \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=collector /out/goflow2 /usr/local/bin/goflow2
COPY goflow2_ntopng_adapter.py run_bridge.py ./
COPY LICENSE THIRD_PARTY_LICENSES/ /usr/share/doc/goflow2-ntopng-bridge/
USER 65532:65532
EXPOSE 2055/udp 1235/tcp
ENTRYPOINT ["python3", "-u", "/app/run_bridge.py"]
