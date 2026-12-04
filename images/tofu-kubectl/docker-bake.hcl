variable "REGISTRY" {
  default = "ghcr.io/wiremind"
}

# Use fixed Debian snapshot version to ensure reproducible builds (see https://snapshot.debian.org/)
variable "DEBIAN_SNAPSHOT_VERSION" {
  default = "20260409T082340Z"
}

// tofu version to install (see https://github.com/opentofu/opentofu/releases/)
variable "TOFU_VERSION" {
  default = "1.11.5"
}

// kubectl versions to bundle alongside tofu
variable "KUBECTL_VERSIONS" {
  default = [
    "v1.33.10", # renovate: datasource=github-releases depName=kubernetes/kubernetes
    "v1.34.6", # renovate: datasource=github-releases depName=kubernetes/kubernetes
    "v1.35.3", # renovate: datasource=github-releases depName=kubernetes/kubernetes
  ]
}

group "default" {
  targets = ["debian13"]
}

target "debian13" {
  name       = "debian13-${replace(replace(k, ".", "-"), "v", "")}"
  matrix     = { k = KUBECTL_VERSIONS }
  context    = "."
  dockerfile = "Containerfile.debian13"
  tags       = ["${REGISTRY}/tofu-kubectl:${TOFU_VERSION}-${k}-debian13"]
  args       = {
    DEBIAN_SNAPSHOT_VERSION = "${DEBIAN_SNAPSHOT_VERSION}"
    KUBECTL_VERSION         = k
    TOFU_VERSION            = TOFU_VERSION
  }
  platforms  = ["linux/amd64", "linux/arm64"]
}
