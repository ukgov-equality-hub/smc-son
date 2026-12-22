// CloudFront Function (viewer-request) for the static site.
// Runtime: cloudfront-js-1.0 (ES5.1 - so use "var", no arrow functions, no template literals)
//
// This file is a Terraform template (see cloudfront.tf). Terraform replaces the BASIC_AUTH_* placeholders below.
//
// It does what the Flask app used to do before a page is served:
//   1. HTTP Basic Authentication (only for environments where a username and password are set)
//   2. Redirects (copied from son/redirects/__init__.py)
//   3. Map the page URL to the file in S3 (e.g. /state-of-the-nation -> /state-of-the-nation/index.html)

var BASIC_AUTH_ENABLED = ${basic_auth_enabled};
var BASIC_AUTH_EXPECTED_HEADER = '${basic_auth_expected_header}';

// First URL segments that are real pages / folders. The "catch-all" redirects below must not apply to these.
var TOP_LEVEL_PATHS_THAT_ARE_NOT_REDIRECTED = [
    'state-of-the-nation',
    'universities',
    'static',
    'privacy-policy',
    'accessibility-statement',
    'cookies',
    'index.html',
    '404.html'
];

function handler(event) {
    var request = event.request;
    var uri = request.uri;

    // 1. HTTP Basic Authentication
    if (BASIC_AUTH_ENABLED) {
        var authHeader = request.headers.authorization;
        if (!authHeader || authHeader.value !== BASIC_AUTH_EXPECTED_HEADER) {
            return {
                statusCode: 401,
                statusDescription: 'Unauthorized',
                headers: {
                    'www-authenticate': { value: 'Basic realm="Social Mobility State of the Nation"' }
                }
            };
        }
    }

    // 2a. Remove trailing slashes (e.g. /universities/ -> /universities)
    //     Pages are served at /foo (not /foo/) so that relative links work the same as they did on the Flask site
    if (uri.length > 1 && uri.charAt(uri.length - 1) === '/') {
        return redirect(uri.replace(/\/+$/, '') || '/');
    }

    // 2b. Redirects (from the Flask app)
    var redirectTarget = getRedirectTarget(uri);
    if (redirectTarget) {
        return redirect(redirectTarget);
    }

    // 3. Map page URLs to index.html files
    request.uri = getS3Key(uri);
    return request;
}

function redirect(location) {
    return {
        statusCode: 302,  // Flask's redirect() used 302
        statusDescription: 'Found',
        headers: {
            'location': { value: location }
        }
    };
}

// Pages are stored in S3 as <path>/index.html
// Page URLs either have no dot in the last segment (e.g. /universities, /.../latest) or end in a version (e.g. /.../2.0)
// Anything else (e.g. .css, .csv, .geojson) is a file and is served as-is
// This must match is_file_url() in freeze.py
function getS3Key(uri) {
    if (uri === '/') {
        return '/index.html';
    }
    var lastSegment = uri.substring(uri.lastIndexOf('/') + 1);
    if (lastSegment.indexOf('.') === -1 || /^\d+\.\d+$/.test(lastSegment)) {
        return uri + '/index.html';
    }
    return uri;
}

// Copied from son/redirects/__init__.py
// Returns the URL to redirect to, or null if this URL should not be redirected
function getRedirectTarget(uri) {
    var match;
    var SON = '/state-of-the-nation';
    var AREA = SON + '/social_mobility_by_area';

    // The feedback form has moved to GOV.UK Forms (this redirect is not in son/redirects/__init__.py)
    if (uri === '/feedback' || uri === '/feedback-received') {
        return 'https://submit.forms.service.gov.uk/form/268306/give-feedback-on-the-social-mobility-data-explorer';
    }

    if (uri === '/drivers_of_social_mobility/research_and_development_environment/university_research_students') {
        return SON + '/drivers_of_social_mobility/research_and_development_environment/postgraduate_education/latest';
    }

    if (uri === '/about-our-analysis') {
        return SON + '/about-our-analysis';
    }

    // /social_mobility_by_area, /social_mobility_by_area/latest, /state-of-the-nation/social_mobility_by_area/latest
    if (uri === '/social_mobility_by_area' || uri === '/social_mobility_by_area/latest' || uri === AREA + '/latest') {
        return AREA;
    }

    // /social_mobility_by_area/<major>.<minor>, /state-of-the-nation/social_mobility_by_area/<major>.<minor>
    match = uri.match(/^(?:\/state-of-the-nation)?\/social_mobility_by_area\/(\d+\.\d+)$/);
    if (match) {
        return AREA + '/by_local_authority/composite_indices/' + match[1];
    }

    // /social_mobility_by_area/<ITL2_regions|203_regions|205_regions>/<area>
    match = uri.match(/^\/social_mobility_by_area\/(ITL2_regions|203_regions|205_regions)\/([^\/]+)$/);
    if (match) {
        return AREA + '/' + match[1] + '/' + match[2];
    }

    // /social_mobility_by_area/<area>
    match = uri.match(/^\/social_mobility_by_area\/([^\/]+)$/);
    if (match) {
        return AREA + '/ITL2_regions/' + match[1];
    }

    // The remaining redirects are "catch-alls" (e.g. /<domain>) so must not apply to real pages
    var firstSegment = uri.split('/')[1];
    if (TOP_LEVEL_PATHS_THAT_ARE_NOT_REDIRECTED.indexOf(firstSegment) !== -1) {
        return null;
    }

    // /<domain>
    match = uri.match(/^\/([^\/]+)$/);
    if (match) {
        return SON + '/' + match[1];
    }

    // /<domain>/<subdomain>/<indicator>
    match = uri.match(/^\/([^\/]+\/[^\/]+\/[^\/]+)$/);
    if (match) {
        return SON + '/' + match[1] + '/latest';
    }

    // /<domain>/<subdomain>/<indicator>/latest
    // /<domain>/<subdomain>/<indicator>/<major>.<minor>
    // /<domain>/<subdomain>/<indicator>/<major>.<minor>/<csv_file_name>.csv
    match = uri.match(/^\/([^\/]+\/[^\/]+\/[^\/]+\/(?:latest|\d+\.\d+|\d+\.\d+\/[^\/]+\.csv))$/);
    if (match) {
        return SON + '/' + match[1];
    }

    return null;
}
