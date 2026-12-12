# Subnet Desk

I can send ten requests to one address and see which server answered each one. Nginx is the front door. Two Python servers, `app1` and `app2`, do the work on a private network. If I stop one server, the other can still answer.

## Start the demo

Start Docker Desktop with Linux containers. Open PowerShell or Terminal and run:

```sh
git clone https://github.com/Adeno2003/Multi-Subnet-Network-Topology-Load-Balancer-Implementation.git
cd Multi-Subnet-Network-Topology-Load-Balancer-Implementation
docker compose up --build -d --wait
docker compose ps
```

Open **http://127.0.0.1:8080**. Select **Round robin** and click **Send 10 requests**. Each row shows the backend name and the actual HTTP status. The first page also tells you which backend served the HTML. Refreshing the page makes another request.

## How the two subnets work

```mermaid
flowchart TD
    Client["Browser on the host"] -->|"127.0.0.1 port 8080"| Gateway
    subgraph Public["public_subnet · 172.28.10.0/24"]
        Gateway["Nginx gateway · port 80"]
    end
    subgraph Private["private_subnet · 172.28.20.0/24"]
        PrivateNIC["Gateway's private network interface"]
        App1["app1 · port 9000"]
        App2["app2 · port 9000"]
        PrivateNIC --> App1
        PrivateNIC --> App2
    end
    Gateway --> PrivateNIC
```

| Service | Networks | How I reach it |
| --- | --- | --- |
| `gateway` | Public and private | Docker forwards local host port 8080 to Nginx port 80. |
| `app1`, `app2` | Private only | Nginx uses their Docker service names on port 9000. Neither backend publishes a host port. |

Docker’s `internal: true` isolates the private bridge from external networks. “Public” means the entry tier of this local demo. The gateway binds to loopback so only a client on the host can use its published port. Someone with control of the Docker host can still inspect or enter the containers.

## What the buttons do

| Request | What I see |
| --- | --- |
| `GET /` | The dashboard and the name of the backend that served it. |
| `GET /api/node` | One backend name in JSON. Nginx takes turns between the two healthy servers. |
| `GET /least/api/node` | The same JSON using least connections. Nginx picks a backend with the fewest active upstream connections. |
| `GET /healthz` | HTTP 200, the word `ok`, and the name of the responding backend. This goes through the gateway to a real backend. |

Ten quick clicks alone cannot tell the two rules apart because both servers may be idle each time. The automated test holds a four-second request open at `/least/api/work`. That backend sends its name immediately. While it is still busy, the test checks which backend answers four short requests.

## Configuration review

| What I checked | What the final setup does |
| --- | --- |
| Exposed ports | Only the gateway has a `ports` entry. Each app belongs only to the internal bridge. QA reads the running container settings and tries both private backend addresses from a public-only client. |
| Service lookup | The upstreams use Docker DNS, shared zones, and `resolve` so Nginx can refresh backend addresses when a container changes. |
| Timeouts and failover | Nginx gives an upstream one second to connect and allows two upstream attempts per request on the listed errors. When an attempt fails, Nginx temporarily avoids that peer for three seconds. |
| Health | Docker checks each app’s `/healthz` before starting the gateway. While serving traffic, Nginx detects failures from actual requests. The demo still has one gateway; both backends depend on it. |
| Routing rules | The default upstream uses round robin. Only the second upstream has `least_conn`. The response body and `X-Backend` header both identify the server that responded. |

[Compose topology](compose.yaml) · [Nginx config](nginx.conf) · [Python backend](app/server.py) · [Browser page](app/index.html)

## Try failover and check isolation

1. Click **Send 10 requests** with both apps up. Look for ten 200s and five answers from each server.
2. Run `docker compose stop app2`. Click **Send 10 requests** again. Look for ten 200s from `app1`.
3. Run `docker compose start app2`. Give Nginx a few seconds to discover the restored server. Click **Send 10 requests**. Both names should appear again.
4. Run `docker compose ps` to see the gateway’s host port. Use the following commands to inspect the running backends and the forwarded requests.

```sh
docker compose port app1 9000
docker compose port app2 9000
docker compose logs --tail=20 gateway
```

Neither port command should print a forwarding address for the backend. On a machine where port 9000 was free before starting the lab, compare these two requests (on Windows use `curl.exe`).

```sh
curl -i --connect-timeout 2 http://127.0.0.1:8080/healthz
curl -i --connect-timeout 2 http://127.0.0.1:9000/healthz
```

The gateway URL should return HTTP 200 and the backend name. The direct connection to port 9000 should be refused. To bind the gateway to HTTP port 80 instead, set `FRONTEND_PORT=80` in your shell before starting Compose and use `http://127.0.0.1`. In the gateway logs, `status` is the final HTTP status sent to the browser. `upstream_status` can show more than one attempt when a request is retried.

In the browser, open **F12 → Network → Fetch/XHR**, then click **Send 10 requests**. Select a request and compare the response body with its `X-Backend` header. Check **Console** for page errors. On Windows, `curl.exe -i http://127.0.0.1:8080/healthz` also displays the status, headers and JSON.

## Run the checks

With the stack running, use Python 3.10+ on the host. Run this while the dashboard is idle so other requests don't change the order of the round-robin sample. It stops and restarts this project's `app2` container.

```sh
python qa/verify.py
```

The browser check uses Playwright and Chrome. GitHub runs it along with the Docker checks. To run it locally:

```sh
python -m pip install playwright==1.58.0
python -m playwright install chromium
python qa/browser.py
```

On Windows, use `py` if that is your Python command. When finished, run `docker compose down`. If local port 8080 is busy, set `FRONTEND_PORT` to a free port in the same shell before starting the stack and the QA scripts. The two default subnet ranges can also be changed with `PUBLIC_CIDR` and `PRIVATE_CIDR` if they overlap a local network.

## Test evidence

| Check | Measured result |
| --- | --- |
| Health and routing | The Nginx configuration check passed. The gateway returned HTTP 200 from app1 at `/healthz`. |
| Round robin | Ten requests alternated from app1 to app2. Each backend served five. |
| Least connections | While app1 held a four-second request open, app2 served all four short requests. |
| Failover and recovery | With app2 stopped, app1 served all ten requests with HTTP 200. After app2 restarted, each backend served five of the next ten. |
| Isolation | A client on the public subnet reached the gateway. Direct connections from that client to either private backend were blocked. The Docker host refused a connection to `127.0.0.1:9000`. |
| Browser | Chrome displayed ten result rows and ten HTTP 200 responses with zero page or console errors. Selecting least connections and sending one request displayed app2, matching the response header. |

[Passing GitHub Actions run](https://github.com/Adeno2003/Multi-Subnet-Network-Topology-Load-Balancer-Implementation/actions/runs/48936303473) · [Download the results, screenshot and routing logs](https://github.com/Adeno2003/Multi-Subnet-Network-Topology-Load-Balancer-Implementation/actions/runs/48936303473/artifacts/16600900589) · [Automated checks](.github/workflows/verify.yml)

## References

[Docker Compose networks](https://docs.docker.com/reference/compose-file/networks/) · [Nginx load balancing](https://nginx.org/en/docs/http/load_balancing.html) · [Nginx upstream settings](https://nginx.org/en/docs/http/ngx_http_upstream_module.html)
