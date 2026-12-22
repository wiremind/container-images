# Wiremind Container Images

Custom container images built and maintained by Wiremind, published to GitHub Container Registry.

## Available Images

| Image | Description | Registry |
| ----- | ----------- | -------- |
| **haproxy** | HAProxy with lua-json for haproxy-ingress auth support | `ghcr.io/wiremind/haproxy` |
| **nginx-vts-exporter** | Nginx with VTS (Virtual host Traffic Status) module | `ghcr.io/wiremind/nginx-vts-exporter` |
| **kubectl** | Kubectl CLI | `ghcr.io/wiremind/kubectl` |
| **buildx** | Docker Buildx CLI | `ghcr.io/wiremind/buildx` |
| **curl-jq** | curl image with jq | `ghcr.io/wiremind/curl-jq` |
| **cnpg-pgmq** | CloudNativePG PostgreSQL with pgmq and pg_partman | `ghcr.io/wiremind/cnpg-pgmq` |
| **uv-helm** | uv, Helm and yq | `ghcr.io/wiremind/uv-helm` |
| **spoa-bouncer** | CrowdSec SPOA bouncer for HAProxy, with the GeoLite2 databases from `datalists` | `ghcr.io/wiremind/spoa-bouncer` |
| **datalists** | IP lists, IP blocklist and GeoLite2 databases for HAProxy and the CrowdSec SPOA bouncer, data only | `ghcr.io/wiremind/datalists` |

## Usage

```bash
# Pull an image
docker pull ghcr.io/wiremind/haproxy:3.0.32-debian13

# Use in Dockerfile
FROM ghcr.io/wiremind/haproxy:3.0.32-debian13
```

## Project Structure

```text
├── images/
│   └── <image-name>/
│       ├── docker-bake.hcl       # Bake config (versions, tags, targets)
│       └── Containerfile*        # One or more Containerfiles
├── .github/workflows/
│   ├── bake.yml                  # Build, push, sign with Cosign
│   ├── test.yml                  # PR: Hadolint linting
│   └── security.yml              # Trivy & Kubescape scans
└── renovate.json                 # Automated dependency updates
```

## Adding a New Image

1. Create directory: `mkdir -p images/my-image`

2. Create `docker-bake.hcl`:

   ```hcl
   variable "REGISTRY" {
     default = "ghcr.io/wiremind"
   }

   variable "VERSIONS" {
     default = ["1.0.0", "1.1.0"]
   }

   group "default" {
     targets = ["my-image"]
   }

   target "my-image" {
     name       = "my-image-${replace(v, ".", "-")}"
     matrix     = { v = VERSIONS }
     context    = "."
     dockerfile = "Containerfile"
     tags       = ["${REGISTRY}/my-image:${v}"]
     args       = { UPSTREAM_TAG = v }
     platforms  = ["linux/amd64"]
   }
   ```

3. Create `Containerfile`:

   ```dockerfile
   # syntax=docker.io/docker/dockerfile-upstream:1.20.0
   ARG UPSTREAM_TAG=1.0.0
   FROM docker.io/library/base:${UPSTREAM_TAG}
   # Your customizations
   ```

4. Push to `main` - CI will automatically build and push all versions.

## datalists: lists that refresh themselves

`datalists` holds the lists HAProxy and the CrowdSec SPOA bouncer read at start, so a pod needs no Internet access to start. The header of [its Containerfile](images/datalists/Containerfile) lists the files.

- It is tagged `latest` only. Whoever uses it pins the digest (`ghcr.io/wiremind/datalists:latest@sha256:...`), and Renovate moves that digest.
- Two images copy it: `haproxy` (`debian13-gcr` only) ships the lists under `/data/lists`, without GeoLite2, and `spoa-bouncer` ships GeoLite2 under `/var/lib/crowdsec/data`. A new `datalists` digest rebuilds both: Renovate opens that update and merges it itself.
- Only GeoLite2 is pinned, in [`docker-bake.hcl`](images/datalists/docker-bake.hcl). P3TERX publishes a release every 3 days, and Renovate merges each one. That merge rebuilds the image, which also fetches the current Cloudflare, OVHcloud and AI crawler lists.
- The IP blocklist merges 11 public threat feeds. [`blocklist.py`](images/datalists/blocklist.py) builds it in a build stage: to add or remove a feed, change its `FEEDS` list. One feed that is down is a warning. Under 9 feeds out of 11, or under 50000 CIDRs, the build fails.
- The build fails when a list is empty or holds something else than its entries, so a broken list never reaches an image.
- `metrics.prom` holds `datalists_build_timestamp_seconds`, the date of the build that downloaded the lists. The lists of an image are never newer than that: an alert on this date says when a pod runs old ones.

P3TERX deletes a release about 6 days after it. If Renovate stops for longer, the pinned release is gone: the build fails with a 404 and Renovate can no longer update it. The images already pushed keep working. To repair, set the three entries of `GEOLITE2` in `docker-bake.hcl` to the newest release, with the checksums this command prints:

```bash
gh api repos/P3TERX/GeoLite.mmdb/releases/latest --jq '.tag_name, (.assets[] | .name + " " + .digest)'
```

## Local Development

### Environment Setup

Shared build variables (e.g., `DEBIAN_SNAPSHOT_VERSION`) are centralized in `.envrc`.

```bash
# Install direnv: https://direnv.net/docs/installation.html
# Then allow the .envrc file:
direnv allow

# Or manually source:
source .envrc
```

### Building Images

```bash
# Preview what will be built
docker buildx bake -f images/haproxy/docker-bake.hcl --print

# Build locally (no push)
docker buildx bake -f images/haproxy/docker-bake.hcl

# Build and push
docker buildx bake -f images/haproxy/docker-bake.hcl --push

# Lint Containerfiles
hadolint images/my-image/Containerfile
```

## CI/CD Workflows

| Workflow | Trigger | Actions |
| -------- | ------- | ------- |
| **bake.yml** | Push to main | Build changed images, push to GHCR, sign with Cosign |
| **test.yml** | Pull Request | Hadolint linting on changed Containerfiles |
| **security.yml** | After build + weekly | Trivy & Kubescape vulnerability scans |

## Security

All images are:

- **Signed** with [Cosign](https://github.com/sigstore/cosign) using keyless signing
- **Scanned** with [Trivy](https://github.com/aquasecurity/trivy) and [Kubescape](https://github.com/kubescape/kubescape)
- **Reproducible** using `SOURCE_DATE_EPOCH` from git commit timestamps

Results are available in the [Security tab](../../security/code-scanning).

## Dependency Updates

[Renovate](https://github.com/renovatebot/renovate) automatically creates PRs for version updates.

## License

See [LICENSE](LICENSE) file.
