
// The site is a static site (built by freeze.py) stored in an S3 bucket (see s3_bucket.tf) and served by CloudFront

// These resources were renamed when we moved from Elastic Beanstalk to a static site.
// The "moved" blocks tell Terraform to update the existing resources in place (rather than deleting and re-creating them)
moved {
  from = aws_cloudfront_cache_policy.cloudfront_cache_policy_for_elastic_beanstalk
  to   = aws_cloudfront_cache_policy.cloudfront_cache_policy
}
moved {
  from = aws_cloudfront_distribution.distribution_for_elastic_beanstalk_environment
  to   = aws_cloudfront_distribution.distribution
}

resource "aws_cloudfront_cache_policy" "cloudfront_cache_policy" {
  name = "${var.service_name_hyphens}--${var.environment_hyphens}-Cache-Policy"
  min_ttl = 0
  default_ttl = 300
  max_ttl = 3600

  // The static site doesn't vary by cookie, header or query string, so none of these are part of the cache key
  // (Basic auth is checked by the CloudFront Function, which runs before the cache, on every request)
  parameters_in_cache_key_and_forwarded_to_origin {
    cookies_config {
      cookie_behavior = "none"
    }
    headers_config {
      header_behavior = "none"
    }
    query_strings_config {
      query_string_behavior = "none"
    }

    enable_accept_encoding_brotli = true
    enable_accept_encoding_gzip = true
  }
}

// Security headers - these used to be added by the Flask app (see add_header in son/__init__.py)
resource "aws_cloudfront_response_headers_policy" "security_headers_policy" {
  name = "${var.service_name_hyphens}--${var.environment_hyphens}--Security-Headers-Policy"

  security_headers_config {
    frame_options {
      frame_option = "DENY"
      override = true
    }
    content_type_options {
      override = true
    }
    content_security_policy {
      override = true
      content_security_policy = join(" ", [
        "default-src 'self';",
        "script-src 'self' 'unsafe-inline' 'unsafe-eval';",
        "script-src-elem 'self' 'unsafe-inline' https://*.googletagmanager.com https://*.google-analytics.com https://code.jquery.com https://d3js.org https://cdnjs.cloudflare.com https://cdn.jsdelivr.net https://cdn.observableusercontent.com;",
        "script-src-attr 'self' 'unsafe-inline';",
        "style-src 'self' 'unsafe-inline';",
        "img-src 'self' blob: data: https://api.mapbox.com;",
        "font-src 'self' data:;",
        "connect-src 'self' https://*.google-analytics.com https://api.postcodes.io;",
        "form-action 'self' https://www.payments.service.gov.uk;",
      ])
    }
  }

  // The Flask app sent "Access-Control-Allow-Origin: *" on every response
  cors_config {
    access_control_allow_credentials = false
    access_control_allow_headers {
      items = ["*"]
    }
    access_control_allow_methods {
      items = ["GET", "HEAD"]
    }
    access_control_allow_origins {
      items = ["*"]
    }
    origin_override = true
  }
}

locals {
  distribution__s3_origin_id = "${var.service_name_hyphens}--${var.environment_hyphens}--S3-origin"

  // Same rule as the Flask app: basic auth is on if both the username and password are set (and not "OFF")
  basic_auth_enabled = (
    var.BASIC_AUTH_USERNAME != "" && var.BASIC_AUTH_USERNAME != "OFF" &&
    var.BASIC_AUTH_PASSWORD != "" && var.BASIC_AUTH_PASSWORD != "OFF"
  )
}

resource "aws_cloudfront_distribution" "distribution" {
  // CloudFront distributions have to be created in the us-east-1 region (for some reason!)
  provider = aws.us-east-1

  comment = "${var.service_name_hyphens}--${var.environment_hyphens}"

  origin {
    domain_name = aws_s3_bucket.static_website_s3_bucket.bucket_regional_domain_name
    origin_id = local.distribution__s3_origin_id
    origin_access_control_id = aws_cloudfront_origin_access_control.oac_for_s3_bucket.id
  }

  price_class = "PriceClass_100"

  aliases = ["${var.dns_record_subdomain_including_dot}${data.aws_route53_zone.route_53_zone_for_our_domain.name}"]

  viewer_certificate {
    acm_certificate_arn = aws_acm_certificate_validation.certificate_validation_waiter.certificate_arn
    cloudfront_default_certificate = false
    minimum_protocol_version = "TLSv1.2_2021"
    ssl_support_method = "sni-only"
  }

  default_root_object = "index.html"

  enabled = true
  is_ipv6_enabled = true

  default_cache_behavior {
    cache_policy_id = aws_cloudfront_cache_policy.cloudfront_cache_policy.id
    response_headers_policy_id = aws_cloudfront_response_headers_policy.security_headers_policy.id
    allowed_methods = ["GET", "HEAD"]
    cached_methods = ["GET", "HEAD"]
    target_origin_id = local.distribution__s3_origin_id
    viewer_protocol_policy = "redirect-to-https"
    compress = true

    function_association {
      event_type = "viewer-request"
      function_arn = aws_cloudfront_function.viewer_request_function.arn
    }
  }

  // S3 returns 403 (not 404) for files that don't exist, because CloudFront isn't allowed to list the bucket
  custom_error_response {
    error_code = 403
    response_code = 404
    response_page_path = "/404.html"
    error_caching_min_ttl = 60
  }
  custom_error_response {
    error_code = 404
    response_code = 404
    response_page_path = "/404.html"
    error_caching_min_ttl = 60
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
      locations = []
    }
  }
}

resource "aws_cloudfront_origin_access_control" "oac_for_s3_bucket" {
  name                              = "${var.service_name_hyphens}--${var.environment_hyphens}--oac_for_s3_bucket"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

// Basic auth, redirects, and mapping page URLs to index.html files - see cloudfront_function.js
resource "aws_cloudfront_function" "viewer_request_function" {
  name    = "${var.service_name_hyphens}--${var.environment_hyphens}--viewer-request-function"
  runtime = "cloudfront-js-1.0"
  publish = true
  code    = templatefile("${path.module}/cloudfront_function.js", {
    basic_auth_enabled = local.basic_auth_enabled
    basic_auth_expected_header = local.basic_auth_enabled ? "Basic ${base64encode("${var.BASIC_AUTH_USERNAME}:${var.BASIC_AUTH_PASSWORD}")}" : ""
  })
}
