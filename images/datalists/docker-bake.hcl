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
    asn = { version = "2027.01.01", checksum = "4071d24ee5b2072b894854ec2a1cda3fe853ee318d40c6f2d1d40c1ed91588bd" }
    # renovate: datasource=github-release-attachments depName=P3TERX/GeoLite.mmdb
    city = { version = "2027.01.01", checksum = "818a6606dbe8aadecf5fbd460e5989bd626e33ae06de1e387fe5ccc76b04dcaa" }
    # renovate: datasource=github-release-attachments depName=P3TERX/GeoLite.mmdb
    country = { version = "2027.01.01", checksum = "693c29da33f7e439593c34f7d0ad78626450379905c014997e6d45939f9a4603" }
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
