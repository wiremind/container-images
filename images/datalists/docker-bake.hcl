variable "REGISTRY" {
  default = "ghcr.io/wiremind"
}

// MaxMind's GeoLite2 databases as P3TERX republishes them: one release, three
// files, each with its sha256. Renovate moves the three together, and that
// change is what rebuilds the image, so it refreshes the unpinned lists too.
// P3TERX deletes a release about 6 days after it: see the README if a build
// fails with a 404.
variable "GEOLITE2" {
  default = {
    # renovate: datasource=github-release-attachments depName=P3TERX/GeoLite.mmdb
    asn = { version = "2026.12.16", checksum = "f539e23a2dfedeecfafe85b188fe22e647352dd3760f469d709f3ce2e7f2ea8e" }
    # renovate: datasource=github-release-attachments depName=P3TERX/GeoLite.mmdb
    city = { version = "2026.12.16", checksum = "d9255ecc72a1b13d0f0f416e15ce3c8b82207cfdb5a3d8ae81aa0fa1af22f02a" }
    # renovate: datasource=github-release-attachments depName=P3TERX/GeoLite.mmdb
    country = { version = "2026.12.16", checksum = "9b4005b7b5ffc2d5dc30cf61cac28785b84190b187cc5236052b0c7fbb29947c" }
  }
}

group "default" {
  targets = ["datalists"]
}

// Tagged `latest` only: the lists have no version of their own. An image or a
// deployment that uses them pins the digest, which Renovate moves.
target "datalists" {
  context    = "."
  dockerfile = "Containerfile"
  tags       = ["${REGISTRY}/datalists:latest"]
  args = {
    GEOLITE2_ASN_VERSION      = GEOLITE2.asn.version
    GEOLITE2_ASN_CHECKSUM     = GEOLITE2.asn.checksum
    GEOLITE2_CITY_VERSION     = GEOLITE2.city.version
    GEOLITE2_CITY_CHECKSUM    = GEOLITE2.city.checksum
    GEOLITE2_COUNTRY_VERSION  = GEOLITE2.country.version
    GEOLITE2_COUNTRY_CHECKSUM = GEOLITE2.country.checksum
  }
  platforms = ["linux/amd64", "linux/arm64"]
  // The IP blocklist has no version and its download is a RUN: from the build
  // cache it would be the list of the first build, forever. check: its date
  // is the date of the build.
  no-cache-filter = ["blocklist", "check"]
}
