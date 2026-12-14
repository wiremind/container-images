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
    asn = { version = "2026.12.13", checksum = "51dbd906de8e462645d4212176855d04af840f092030261e62341ca2194baae2" }
    # renovate: datasource=github-release-attachments depName=P3TERX/GeoLite.mmdb
    city = { version = "2026.12.13", checksum = "631ecaf0c82a82efd632fbd80b2893b5972dc96b8ddaae838750b28b693793a1" }
    # renovate: datasource=github-release-attachments depName=P3TERX/GeoLite.mmdb
    country = { version = "2026.12.13", checksum = "77823b0aec653cbd3fe88dc234524c2468430593b6874023e44db83252d08dac" }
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
