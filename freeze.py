"""
Builds a static copy of the website, ready to upload to S3 / CloudFront.

Locally we still run the site with Flask. During deployment, GitHub Actions runs this script
and uploads the output folder (build/static-site) to S3.

How it works:
  - Frozen-Flask requests every URL from the Flask app (in-process, no server needed)
    and writes each response to a file.
  - We tell it which URLs exist using "generators" (below), driven from the same content
    folders / CSV files that the Flask routes read from. This catches pages that are only
    linked to from JavaScript (e.g. area search, university search), which a crawler would miss.
  - Pages are written as <path>/index.html (e.g. /state-of-the-nation/x -> state-of-the-nation/x/index.html).
    CloudFront will need a small function to rewrite /foo -> /foo/index.html.
  - Redirects are NOT frozen. They will need to be handled by the CloudFront function.
  - Finally, we check every internal link / script / image in the output and report any
    that don't point at a file that exists.

Usage:
  python freeze.py
"""
import csv
import glob
import os
import posixpath
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, unquote

os.environ.setdefault('FLASK_ENV', 'production')

from bs4 import BeautifulSoup  # noqa: E402
from flask_frozen import Freezer  # noqa: E402

from son import create_app  # noqa: E402
from son.utils.menu import menu, url_link  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent
CONTENT_DIR = REPO_ROOT / 'son' / 'content'
OUTPUT_DIR = Path(os.environ.get('STATIC_SITE_OUTPUT_DIR', REPO_ROOT / 'build' / 'static-site')).resolve()

def is_file_url(url_path: str) -> bool:
    """
    Pages: last URL segment has no dot (e.g. /state-of-the-nation, /.../latest) or is a page version (e.g. /.../2.0)
      -> saved as <path>/index.html
    Files: anything else with an extension (e.g. .css, .csv, .geojson, .zip) -> saved as-is
    """
    last_segment = url_path.rstrip('/').rsplit('/', 1)[-1]
    if '.' not in last_segment or re.fullmatch(r'\d+\.\d+', last_segment):
        return False
    return True


def url_path_to_file_path(url_path: str) -> str:
    if url_path.endswith('/'):
        return url_path.lstrip('/') + 'index.html'
    if is_file_url(url_path):
        return url_path.lstrip('/')
    return url_path.lstrip('/') + '/index.html'


class StaticSiteFreezer(Freezer):
    def urlpath_to_filepath(self, path):
        return url_path_to_file_path(path)


def read_csv_column(csv_path: Path, column_name: str):
    with open(csv_path, encoding='utf-8-sig', errors='ignore') as csv_file:
        return [row[column_name] for row in csv.DictReader(csv_file) if row.get(column_name)]


app = create_app()
app.config.update(
    FREEZER_DESTINATION=str(OUTPUT_DIR),
    FREEZER_REDIRECT_POLICY='ignore',  # Redirects will be done by CloudFront
    FREEZER_IGNORE_MIMETYPE_WARNINGS=False,
)
freezer = StaticSiteFreezer(app, with_no_argument_rules=False, log_url_for=True)


# ---------------------------------------------------------------------------------------------------
# Generators: one per Flask endpoint that we want in the static site
# ---------------------------------------------------------------------------------------------------

@freezer.register_generator
def no_argument_pages():
    # Deliberately NOT included: feedback.* (being replaced by a 3rd party service),
    # shared.health_check (only used by the Elastic Beanstalk load balancer), redirects.*
    for endpoint in [
        'shared.index',
        'shared.privacy_policy',
        'shared.accessibility_statement',
        'shared.cookies',
        'son.index',
        'son.about_our_analysis',
        'universities.index',
        'universities.by_university_homepage',
        'universities.rankings_homepage',
        'universities.about_the_data',
    ]:
        yield endpoint, {}


@freezer.register_generator
def son_domain_page():
    for md_file in sorted((CONTENT_DIR / 'son').glob('*.md')):
        yield 'son.domain_page', {'domain': md_file.stem}


@freezer.register_generator
def son_indicator_pages():
    # content/son/<domain>/<subdomain>/<indicator>/<major>.<minor>.md
    for md_file in sorted((CONTENT_DIR / 'son').glob('*/*/*/*.md')):
        match = re.fullmatch(r'(\d+)\.(\d+)\.md', md_file.name)
        if not match:
            continue
        indicator_dir = md_file.parent
        domain, subdomain, indicator = indicator_dir.parent.parent.name, indicator_dir.parent.name, indicator_dir.name
        major_version, minor_version = match.groups()

        yield 'son.indicator_page_with_version', {
            'domain': domain, 'subdomain': subdomain, 'indicator': indicator,
            'major_version': major_version, 'minor_version': minor_version,
        }
        yield 'son.indicator_page_latest', {'domain': domain, 'subdomain': subdomain, 'indicator': indicator}


@freezer.register_generator
def son_csv_file_download():
    # content/son/<domain>/<subdomain>/<indicator>/<major>.<minor>/<file>.csv
    for csv_file in sorted((CONTENT_DIR / 'son').glob('*/*/*/*/*.csv')):
        version_dir = csv_file.parent
        match = re.fullmatch(r'(\d+)\.(\d+)', version_dir.name)
        if not match:
            continue
        indicator_dir = version_dir.parent
        yield 'son.csv_file_download', {
            'domain': indicator_dir.parent.parent.name,
            'subdomain': indicator_dir.parent.name,
            'indicator': indicator_dir.name,
            'major_version': match.group(1),
            'minor_version': match.group(2),
            'csv_file_name': csv_file.stem,
        }


@freezer.register_generator
def son_area_pages():
    for area in menu['areas']:
        yield 'son.area_page_ITL2', {'area': url_link(area['name'])}

    composite_indices_dir = CONTENT_DIR / 'son' / 'social_mobility_by_area' / 'by_local_authority' / 'composite_indices'
    for region_url in read_csv_column(composite_indices_dir / '2.0' / 'composite-indices-2.0--all.csv', 'region_url'):
        yield 'son.area_page_203_regions', {'area': region_url}
    for region_url in read_csv_column(composite_indices_dir / '4.0' / 'composite-indices-4.0--all.csv', 'region_url'):
        yield 'son.area_page_205_regions', {'area': region_url}


@freezer.register_generator
def universities_pages():
    universities_dir = CONTENT_DIR / 'universities' / '2026'

    for university_slug in read_csv_column(universities_dir / 'university-rankings--full-dataset.csv', 'university_slug'):
        yield 'universities.by_university', {'university_slug': university_slug}
    for csv_file in sorted((universities_dir / 'by-university').glob('*.csv')):
        yield 'universities.by_university_csv_file', {'filename': csv_file.stem}

    for md_file in sorted((universities_dir / 'rankings').glob('*.md')):
        yield 'universities.individual_ranking', {'ranking_slug': md_file.stem}
    for csv_file in sorted((universities_dir / 'rankings').glob('*.csv')):
        yield 'universities.rankings_csv_file', {'filename': csv_file.stem}

    for csv_file in sorted(universities_dir.glob('*.csv')):
        yield 'universities.download_the_data_csv_file', {'filename': csv_file.stem}


# ---------------------------------------------------------------------------------------------------
# Error page
# ---------------------------------------------------------------------------------------------------

def write_404_page():
    response = app.test_client().get('/this-page-does-not-exist--static-site-404')
    (OUTPUT_DIR / '404.html').write_bytes(response.data)


# ---------------------------------------------------------------------------------------------------
# Broken link check
# ---------------------------------------------------------------------------------------------------

# Links that we know don't point at a file in the static site.
# These are reported, but don't fail the build. Any OTHER missing link target fails the build.
KNOWN_MISSING_LINK_TARGETS = {
    # The feedback form isn't part of the static site - it's being replaced by a 3rd party service
    '/feedback': 'Feedback form - to be replaced by a 3rd party service',

    # Redirects - handled by the CloudFront Function (terraform/cloudfront_function.js)
    '/state-of-the-nation/social_mobility_by_area/latest': 'Redirect (CloudFront Function)',
    '/state-of-the-nation/social_mobility_by_area/1.0': 'Redirect (CloudFront Function)',
    '/state-of-the-nation/social_mobility_by_area/2.0': 'Redirect (CloudFront Function)',

    # These were already broken on the Flask site (they returned a 404 or 500)
    '/state-of-the-nation/drivers_of_social_mobility/educational_opportunities_and_quality_of_schooling/further_education_and_training_opportunities/2.0/DR21-2.0-further-education-and-training-opportunities--full-dataset.csv': 'Already broken (file does not exist)',
    '/state-of-the-nation/drivers_of_social_mobility/research_and_development_environment/university_research_students/1.0': 'Already broken (page does not exist)',
    '/state-of-the-nation/social_mobility_by_area/by_local_authority/occupational_structure/4.0/IN11-4.0-level-of-development-at-age-5--full-dataset.csv': 'Already broken (file does not exist)',
}


def get_links(html: str):
    soup = BeautifulSoup(html, 'html.parser')
    for attribute in ('href', 'src'):
        for element in soup.find_all(attrs={attribute: True}):
            yield element[attribute].strip()


def find_broken_links():
    broken = {}  # target url -> set of pages linking to it
    for html_file in OUTPUT_DIR.rglob('*.html'):
        if html_file == OUTPUT_DIR / '404.html':
            continue
        page_url = '/' + html_file.relative_to(OUTPUT_DIR).as_posix()
        # Pages are served at /foo (not /foo/), same as the Flask site, so relative links resolve the same way
        page_url = (page_url[:-len('/index.html')] or '/') if page_url.endswith('/index.html') else page_url
        for link in get_links(html_file.read_text(encoding='utf-8', errors='ignore')):
            parts = urlsplit(link)
            if parts.scheme or parts.netloc or link.startswith('#') or '{{' in link or '${' in link:
                continue
            if not parts.path:
                continue
            if parts.path.startswith('/'):
                target = parts.path
            else:
                page_dir = page_url if page_url.endswith('/') else posixpath.dirname(page_url) + '/'
                target = posixpath.normpath(posixpath.join(page_dir, parts.path))
            target = unquote(target)
            if target != '/' and not (OUTPUT_DIR / url_path_to_file_path(target)).is_file():
                broken.setdefault(target, set()).add(page_url)
    return broken


# ---------------------------------------------------------------------------------------------------
# Local preview server (behaves like CloudFront will: /foo -> /foo/index.html, 404.html for missing files)
# ---------------------------------------------------------------------------------------------------

def serve(port: int):
    import http.server
    import socketserver

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(OUTPUT_DIR), **kwargs)

        def send_head(self):
            parts = urlsplit(self.path)
            file_path = OUTPUT_DIR / unquote(url_path_to_file_path(parts.path))
            if not file_path.is_file():
                self.send_response(404)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                return open(OUTPUT_DIR / '404.html', 'rb')
            self.path = '/' + file_path.relative_to(OUTPUT_DIR).as_posix()
            return super().send_head()

    with socketserver.ThreadingTCPServer(('0.0.0.0', port), Handler) as httpd:
        print(f"Serving {OUTPUT_DIR} at http://localhost:{port}")
        httpd.serve_forever()


if __name__ == '__main__':
    if '--serve' in sys.argv:
        serve(int(os.environ.get('PORT', 8000)))

    if '--check-links-only' not in sys.argv:
        print(f"Freezing site to {OUTPUT_DIR} ...")
        urls = freezer.freeze()
        write_404_page()
        print(f"Wrote {len(urls)} URLs (+ 404.html)")

    broken = find_broken_links()
    known = {target: pages for target, pages in broken.items() if target in KNOWN_MISSING_LINK_TARGETS}
    unexpected = {target: pages for target, pages in broken.items() if target not in KNOWN_MISSING_LINK_TARGETS}

    if known:
        print(f"\n{len(known)} known missing link target(s) (see KNOWN_MISSING_LINK_TARGETS):")
        for target in sorted(known):
            print(f"  {target}  (linked from {len(known[target])} page(s)) - {KNOWN_MISSING_LINK_TARGETS[target]}")

    if unexpected:
        print(f"\nERROR: {len(unexpected)} internal link target(s) are missing from the static site:")
        for target in sorted(unexpected):
            pages = sorted(unexpected[target])
            print(f"  {target}  (linked from {len(pages)} page(s), e.g. {pages[0]})")
        sys.exit(1)

    print("\nNo unexpected broken internal links found")
