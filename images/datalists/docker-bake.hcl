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
    asn = { version = "2026.12.19", checksum = "db30ca4668ceedfa6801c8df1423a28d85426c6f11fbf5fda92cbfdcf12308c7" }
    # renovate: datasource=github-release-attachments depName=P3TERX/GeoLite.mmdb
    city = { version = "2026.12.19", checksum = "df31cb440ed13ce2c080d1f84193013c2bce96164e8433a729fa01bb9d1cd147" }
    # renovate: datasource=github-release-attachments depName=P3TERX/GeoLite.mmdb
    country = { version = "2026.12.19", checksum = "de67280f64400fb01000c536aa32a0df09c97430b8e3bd13a7611c0d0bbb5fbd" }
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
