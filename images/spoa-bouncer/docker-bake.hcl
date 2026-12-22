variable "REGISTRY" {
  default = "ghcr.io/wiremind"
}

// Upstream's releases (see https://github.com/crowdsecurity/cs-haproxy-spoa-bouncer/releases)
variable "SPOA_BOUNCER_VERSION" {
  default = "v0.4.1" # renovate: datasource=docker depName=ghcr.io/crowdsecurity/spoa-bouncer
}

group "default" {
  targets = ["spoa-bouncer"]
}

target "spoa-bouncer" {
  context    = "."
  dockerfile = "Containerfile"
  tags       = ["${REGISTRY}/spoa-bouncer:${SPOA_BOUNCER_VERSION}"]
  args       = { UPSTREAM_TAG = SPOA_BOUNCER_VERSION }
  platforms  = ["linux/amd64", "linux/arm64"]
}
