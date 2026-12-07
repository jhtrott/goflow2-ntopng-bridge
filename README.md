# GoFlow2 ntopng bridge

Run GoFlow2 and a small ZMQ adapter in one Docker container. The router exports
NetFlow or IPFIX over UDP. GoFlow2 decodes it, and the adapter publishes flow
records as ZMQ JSON for ntopng Professional. No nProbe is required.

This project has been developed against a MikroTik NetFlow v9 feed. GoFlow2 also
decodes IPFIX, but end-to-end IPFIX has not yet been validated with this bridge.
The bridge forwards basic flow metadata, including counters and interface
indexes. It does not provide nProbe-specific stats, DPI, or post-NAT field
mapping.

## Build and run

1. Copy `.env.example` to `.env`. Set `BRIDGE_BIND_IP` to the Docker host's
   LAN address if the router or ntopng needs to reach it. The default binds
   to loopback. Choose free host ports if running an existing collector.
2. Build and start the bridge:

   ```sh
   docker compose up -d --build
   docker compose logs -f bridge
   ```

3. Point a test NetFlow export at the Docker host's UDP port
   (`12055` by default). Wait for `Published 1 flow(s)` in the logs.
4. Point ntopng at the Docker host's ZMQ port, for example
   `zmq://<docker-host>:1235`. The bridge publishes cleartext ZMQ.
   Keep ntopng configured to accept cleartext on a trusted network.
5. Verify that Live Flows appear before removing your old export or input.
   Avoid ingesting the same feeds twice in a production ntopng instance.

GoFlow2 is pinned to v2.2.7. Its JSON goes directly into the adapter, rather
than through the Docker log stream. If either process exits unexpectedly,
the container exits so Compose can restart it.

## Test the adapter

```sh
python3 -m unittest discover -s tests -v
```

## License

Bridge code is MIT. GoFlow2 is BSD-3-Clause. Its upstream notice is included
in the repository and container.
