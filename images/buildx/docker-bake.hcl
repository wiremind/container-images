variable "REGISTRY" {
  default = "ghcr.io/wiremind"
}

# Latest buildx release (see https://github.com/docker/buildx/releases). Renovate updates it.
variable "BUILDX_VERSION" {
  default = "v0.39.1" # renovate: datasource=github-releases depName=docker/buildx
}

# Use fixed Debian snapshot version to ensure reproducible builds (see https://snapshot.debian.org/)
variable "DEBIAN_SNAPSHOT_VERSION" {
  default = "20260406T144517Z"
}

group "default" {
  targets = ["debian13"]
}

target "debian13" {
  context    = "."
  dockerfile = "Containerfile.debian13"
  tags       = ["${REGISTRY}/buildx:${BUILDX_VERSION}-debian13"]
  args       = {
    DEBIAN_SNAPSHOT_VERSION = "${DEBIAN_SNAPSHOT_VERSION}",
    BUILDX_VERSION = "${BUILDX_VERSION}",
  }
  platforms  = ["linux/amd64", "linux/arm64"]
}
