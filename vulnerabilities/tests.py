import copy
import json
from http.client import IncompleteRead
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from .forms import SearchForm
from .services import (
    MAX_RESPONSE_BYTES,
    OUTBOUND_LOCK,
    NVDRequestLimit,
    NVDUnavailable,
    detail,
    enforce_browser_limit,
    search,
)

CVE_ID = "CVE-2021-44228"
PAYLOAD = {
    "resultsPerPage": 10,
    "startIndex": 0,
    "totalResults": 1,
    "vulnerabilities": [
        {
            "cve": {
                "id": CVE_ID,
                "descriptions": [{"lang": "en", "value": "Example vulnerability description."}],
                "published": "2021-12-10T10:15:09.143",
                "lastModified": "2025-10-01T12:00:00.000",
                "vulnStatus": "Analyzed",
                "metrics": {
                    "cvssMetricV31": [
                        {
                            "source": "nvd@nist.gov",
                            "type": "Primary",
                            "cvssData": {
                                "baseScore": 10.0,
                                "baseSeverity": "CRITICAL",
                                "vectorString": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
                            },
                        }
                    ]
                },
                "weaknesses": [{"description": [{"lang": "en", "value": "CWE-502"}]}],
            }
        }
    ],
}


@override_settings(NVD_API_KEY="")
class NVDServiceTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.transport = self.enterContext(patch("vulnerabilities.services.build_opener"))
        self.response = Mock()
        self.transport.return_value.open.return_value.__enter__.return_value = self.response
        self.response.read.return_value = json.dumps(PAYLOAD).encode()

    def test_keyword_request_parameters_and_parsed_record(self):
        result = search("Django framework")
        request = self.transport.return_value.open.call_args.args[0]
        self.assertEqual(urlparse(request.full_url).netloc, "services.nvd.nist.gov")
        self.assertEqual(
            parse_qs(urlparse(request.full_url).query),
            {"keywordSearch": ["Django framework"], "resultsPerPage": ["10"], "startIndex": ["0"]},
        )
        self.assertIn("Django%20framework", request.full_url)
        self.assertEqual(self.transport.return_value.open.call_args.kwargs["timeout"], 10)
        record = result["records"][0]
        self.assertEqual(record["id"], CVE_ID)
        self.assertEqual(record["metric"]["severity"], "CRITICAL")
        self.assertEqual(record["metric"]["score"], 10)
        self.assertIsNotNone(record["published"].tzinfo)
        self.assertEqual(record["weaknesses"], ["CWE-502"])
        self.assertEqual(record["nvd_url"], "https://nvd.nist.gov/vuln/detail/" + CVE_ID)
        self.response.read.assert_called_once_with(MAX_RESPONSE_BYTES + 1)

    def test_native_filters_use_correct_family_and_inclusive_utc_dates(self):
        from datetime import date

        search(
            "Django",
            severity="HIGH",
            version="4.0",
            published_from=date(2025, 1, 1),
            published_to=date(2025, 4, 30),
        )
        request = self.transport.return_value.open.call_args.args[0]
        params = parse_qs(urlparse(request.full_url).query)
        self.assertEqual(params["cvssV4Severity"], ["HIGH"])
        self.assertEqual(params["pubStartDate"], ["2025-01-01T00:00:00.000Z"])
        self.assertEqual(params["pubEndDate"], ["2025-04-30T23:59:59.999Z"])
        self.assertEqual(detail(CVE_ID)["id"], CVE_ID)
        self.transport.return_value.open.assert_called_once()

    def test_filter_changes_do_not_read_unfiltered_cache(self):
        search("Django")
        with self.assertRaises(NVDRequestLimit):
            search("Django", severity="HIGH")
        self.transport.return_value.open.assert_called_once()

    def test_exact_cve_uses_current_cve_ids_parameter(self):
        search("cve-2021-44228")
        request = self.transport.return_value.open.call_args.args[0]
        params = parse_qs(urlparse(request.full_url).query)
        self.assertEqual(params["cveIds"], [CVE_ID])
        self.assertNotIn("cveId", params)
        self.assertNotIn("keywordSearch", params)
        self.assertIsNone(request.get_header("Apikey"))

    @override_settings(NVD_API_KEY="synthetic-test-key")
    def test_optional_key_only_in_header(self):
        search(CVE_ID)
        request = self.transport.return_value.open.call_args.args[0]
        self.assertEqual(request.get_header("Apikey"), "synthetic-test-key")
        self.assertNotIn("synthetic-test-key", request.full_url)
        self.assertNotIn("apiKey", request.full_url)

    def test_search_and_detail_cache_reuse(self):
        first = search("Django")
        second = search("  django  ")
        record = detail(CVE_ID)
        self.assertEqual(first, second)
        self.assertEqual(record, first["records"][0])
        self.transport.return_value.open.assert_called_once()

    def test_empty_response_is_cached(self):
        self.response.read.return_value = b'{"totalResults":0,"vulnerabilities":[]}'
        self.assertEqual(search("no matches")["records"], [])
        self.assertEqual(search("no matches")["total"], 0)
        self.transport.return_value.open.assert_called_once()

    def test_missing_optional_fields(self):
        self.response.read.return_value = json.dumps(
            {"totalResults": 1, "vulnerabilities": [{"cve": {"id": CVE_ID}}]}
        ).encode()
        record = detail(CVE_ID)
        self.assertEqual(record["description"], "Description not available.")
        self.assertEqual(record["metric"], {})
        self.assertIsNone(record["published"])
        self.assertEqual(record["status"], "Not provided")

    def test_english_description_preferred_and_fallback_language_supported(self):
        payload = copy.deepcopy(PAYLOAD)
        cve = payload["vulnerabilities"][0]["cve"]
        cve["descriptions"] = [
            {"lang": "es", "value": "Spanish text"},
            {"lang": "en", "value": "English text"},
        ]
        self.response.read.return_value = json.dumps(payload).encode()
        self.assertEqual(detail(CVE_ID)["description"], "English text")
        cache.clear()
        cve["descriptions"] = [{"lang": "es", "value": "Spanish text"}]
        self.response.read.return_value = json.dumps(payload).encode()
        self.assertEqual(detail(CVE_ID)["description"], "Spanish text")

    def test_cvss_v4_v3_and_v2_fallbacks(self):
        for key, version, score, expected in [
            ("cvssMetricV40", "4.0", 9.5, "CRITICAL"),
            ("cvssMetricV31", "3.1", 0.0, "NONE"),
            ("cvssMetricV30", "3.0", 5.5, "MEDIUM"),
            ("cvssMetricV2", "2.0", 7.5, "HIGH"),
        ]:
            with self.subTest(version=version):
                cache.clear()
                payload = copy.deepcopy(PAYLOAD)
                payload["vulnerabilities"][0]["cve"]["metrics"] = {
                    key: [{"cvssData": {"baseScore": score}}]
                }
                self.response.read.return_value = json.dumps(payload).encode()
                metric = detail(CVE_ID)["metric"]
                self.assertEqual(metric["version"], version)
                self.assertEqual(metric["severity"], expected)
                self.assertEqual(metric["score"], score)

    def test_valid_nvd_metric_preferred_over_secondary_source(self):
        payload = copy.deepcopy(PAYLOAD)
        payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"].insert(
            0, {"source": "other", "type": "Secondary", "cvssData": {"baseScore": 2}}
        )
        self.response.read.return_value = json.dumps(payload).encode()
        self.assertEqual(detail(CVE_ID)["metric"]["score"], 10)

    def test_malformed_optional_values_do_not_crash(self):
        payload = copy.deepcopy(PAYLOAD)
        cve = payload["vulnerabilities"][0]["cve"]
        cve.update(
            descriptions=None,
            published="invalid",
            lastModified={},
            weaknesses=[None],
            metrics={"cvssMetricV31": [None, {"cvssData": {"baseScore": True}}]},
        )
        self.response.read.return_value = json.dumps(payload).encode()
        record = detail(CVE_ID)
        self.assertEqual(record["metric"], {})
        self.assertIsNone(record["published"])
        self.assertIsNone(record["modified"])

    def test_invalid_input_never_calls_api(self):
        for query in ["", "x", "a" * 101, "CVE-2021-bad", "word\x00", "word\nother"]:
            with self.subTest(query=query), self.assertRaises(ValidationError):
                search(query)
        for page in [0, 21, -1, True, "2"]:
            with self.subTest(page=page), self.assertRaises(ValidationError):
                search("Django", page)
        with self.assertRaises(ValidationError):
            search(CVE_ID, 2)
        self.transport.return_value.open.assert_not_called()

    def test_query_parameters_cannot_inject_another_endpoint_or_api_key(self):
        query = "https://evil.example/?apiKey=attack&resultsPerPage=2000"
        search(query)
        request = self.transport.return_value.open.call_args.args[0]
        parsed = urlparse(request.full_url)
        self.assertEqual(parsed.netloc, "services.nvd.nist.gov")
        params = parse_qs(parsed.query)
        self.assertEqual(params["keywordSearch"], [query])
        self.assertEqual(params["resultsPerPage"], ["10"])
        self.assertNotIn("apiKey", params)

    def test_pagination_is_bounded(self):
        payload = copy.deepcopy(PAYLOAD)
        payload["totalResults"] = 1000
        self.response.read.return_value = json.dumps(payload).encode()
        result = search("Django", 20)
        self.assertFalse(result["has_next"])
        self.assertTrue(result["has_previous"])
        self.assertTrue(result["limited"])
        request = self.transport.return_value.open.call_args.args[0]
        self.assertEqual(parse_qs(urlparse(request.full_url).query)["startIndex"], ["190"])

    def test_malformed_response_is_safe_and_failure_cached(self):
        for raw in [
            b"not json",
            b"[" * 1500 + b"]" * 1500,
            b"[]",
            b"{}",
            b'{"totalResults":-1,"vulnerabilities":[]}',
            b'{"totalResults":true,"vulnerabilities":[]}',
            b'{"totalResults":1,"vulnerabilities":[{"cve":{}}]}',
        ]:
            with self.subTest(raw=raw):
                cache.clear()
                self.response.read.return_value = raw
                with self.assertRaises(NVDUnavailable):
                    search("Django")
                self.transport.return_value.open.reset_mock()
                with self.assertRaises(NVDUnavailable):
                    search("Django")
                self.transport.return_value.open.assert_not_called()

    def test_response_size_is_bounded(self):
        self.response.read.return_value = b"x" * (MAX_RESPONSE_BYTES + 1)
        with self.assertRaises(NVDUnavailable):
            search("Django")

    def test_network_timeout_and_incomplete_reads_are_safe(self):
        for error in [TimeoutError(), URLError("private diagnostic"), IncompleteRead(b"partial")]:
            with self.subTest(error=type(error).__name__):
                cache.clear()
                self.transport.return_value.open.side_effect = error
                with self.assertRaises(NVDUnavailable) as raised:
                    search("Django")
                self.assertNotIn("private diagnostic", str(raised.exception))
                self.assertTrue(OUTBOUND_LOCK.acquire(blocking=False))
                OUTBOUND_LOCK.release()

    def test_http_errors_are_safe_and_rate_limits_back_off_globally(self):
        for code in [400, 403, 429, 500, 302]:
            with self.subTest(code=code):
                cache.clear()
                self.transport.return_value.open.side_effect = HTTPError(
                    "https://services.nvd.nist.gov/",
                    code,
                    "private diagnostic",
                    {"Retry-After": "45"},
                    None,
                )
                with self.assertRaises(NVDUnavailable):
                    search("Django")
                self.assertEqual(bool(cache.get("nvd:backoff")), code in {403, 429})
                self.transport.return_value.open.reset_mock()
                if code in {403, 429}:
                    with self.assertRaises(NVDUnavailable):
                        search("another query")
                    self.transport.return_value.open.assert_not_called()

    def test_global_spacing_preserves_cached_reads(self):
        search("Django")
        self.assertEqual(search("Django")["total"], 1)
        with self.assertRaises(NVDRequestLimit):
            search("uncached query")
        self.transport.return_value.open.assert_called_once()

    def test_inflight_request_prevents_another_external_request(self):
        with OUTBOUND_LOCK:
            with self.assertRaises(NVDRequestLimit):
                search("Django")
        self.transport.return_value.open.assert_not_called()

    def test_partial_records_are_skipped_with_warning(self):
        payload = copy.deepcopy(PAYLOAD)
        payload["totalResults"] = 2
        payload["vulnerabilities"].append({"cve": {"id": "javascript:alert(1)"}})
        self.response.read.return_value = json.dumps(payload).encode()
        result = search("Django")
        self.assertEqual(len(result["records"]), 1)
        self.assertTrue(result["partial"])

    def test_exact_lookup_does_not_accept_a_different_record(self):
        with self.assertRaises(NVDUnavailable):
            search("CVE-2020-12345")

    def test_visitor_limit_is_enforced_without_network_requests(self):
        for _ in range(20):
            enforce_browser_limit("synthetic user")
        with self.assertRaises(NVDRequestLimit):
            enforce_browser_limit("synthetic user")
        enforce_browser_limit("different user")
        self.transport.return_value.open.assert_not_called()


@override_settings(NVD_API_KEY="")
class ExplorerViewTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.transport = self.enterContext(patch("vulnerabilities.services.build_opener"))
        response = self.transport.return_value.open.return_value.__enter__.return_value
        response.read.return_value = json.dumps(PAYLOAD).encode()
        self.response = response
        self.url = reverse("vulnerabilities:explorer")

    def test_landing_page_navigation_and_loading_markup(self):
        response = self.client.get(self.url)
        self.assertContains(response, "Vulnerability Explorer")
        self.assertContains(response, "Searching NVD. Please wait")
        self.assertContains(response, 'for="id_q"')
        self.assertContains(response, "not endorsed or certified")
        self.transport.return_value.open.assert_not_called()

    def test_success_cards_and_detail_cached(self):
        response = self.client.get(self.url, {"q": "Django"})
        self.assertContains(response, CVE_ID)
        self.assertContains(response, "Critical")
        self.assertContains(response, "10.0 / 10")
        self.assertContains(response, "10 Dec 2021")
        self.assertContains(response, "1 Oct 2025")
        self.assertContains(response, "Official NVD record")
        response = self.client.get(reverse("vulnerabilities:detail", args=[CVE_ID]))
        self.assertContains(response, "CWE-502")
        self.assertContains(response, "CVSS vector")
        self.transport.return_value.open.assert_called_once()

    def test_version_filter_and_order_keep_nvd_pagination(self):
        payload = copy.deepcopy(PAYLOAD)
        payload["totalResults"] = 12
        self.response.read.return_value = json.dumps(payload).encode()
        response = self.client.get(self.url, {"q": "Django", "version": "4.0", "order": "score"})
        self.assertContains(response, "No assessments match on this page")
        self.assertContains(response, "12 NVD matches")
        self.assertContains(response, "version=4.0&amp;order=score&amp;page=2")
        request = self.transport.return_value.open.call_args.args[0]
        self.assertNotIn("cvssV4Metrics", request.full_url)
        self.assertEqual(detail(CVE_ID)["metric"]["version"], "3.1")

    def test_score_sort_uses_matching_metric_without_rewriting_the_detail(self):
        payload = copy.deepcopy(PAYLOAD)
        first = payload["vulnerabilities"][0]["cve"]
        first["metrics"]["cvssMetricV40"] = [{"cvssData": {"baseScore": 4.0}}]
        second = copy.deepcopy(first)
        second["id"] = "CVE-2025-31000"
        second["metrics"]["cvssMetricV31"] = [{"cvssData": {"baseScore": 9.0}}]
        payload["vulnerabilities"].append({"cve": second})
        payload["totalResults"] = 2
        self.response.read.return_value = json.dumps(payload).encode()
        response = self.client.get(self.url, {"q": "Django", "version": "3.1", "order": "score"})
        records = response.context["result"]["records"]
        self.assertEqual(
            [(record["id"], record["metric"]["score"]) for record in records],
            [(CVE_ID, 10.0), (second["id"], 9.0)],
        )
        self.assertEqual(detail(CVE_ID)["metric"]["version"], "4.0")
        self.transport.return_value.open.assert_called_once()

    def test_invalid_filter_ranges_do_not_call_nvd(self):
        for filters in [
            {"severity": "CRITICAL", "version": "2.0"},
            {"published_from": "2025-01-01"},
            {"published_from": "2025-01-01", "published_to": "2025-05-01"},
        ]:
            with self.subTest(filters=filters):
                self.assertContains(
                    self.client.get(self.url, {"q": "Django", **filters}),
                    "Check your entries",
                    status_code=400,
                )
        self.transport.return_value.open.assert_not_called()

    def test_empty_search_and_missing_detail(self):
        self.response.read.return_value = b'{"totalResults":0,"vulnerabilities":[]}'
        self.assertContains(self.client.get(self.url, {"q": CVE_ID}), "No matching vulnerabilities")
        response = self.client.get(reverse("vulnerabilities:detail", args=[CVE_ID]))
        self.assertContains(response, "Record not found", status_code=404)

    def test_invalid_inputs_are_local_and_accessible(self):
        for params in [
            {"q": ""},
            {"q": "x"},
            {"q": "x" * 101},
            {"q": "CVE-bad"},
            {"q": "Django", "page": "0"},
            {"q": "Django", "page": "21"},
            {"q": "Django", "page": "no"},
            {"q": CVE_ID, "page": "2"},
        ]:
            response = self.client.get(self.url, params)
            self.assertEqual(response.status_code, 400)
            self.assertTrue(response.context["form"].errors)
        self.transport.return_value.open.assert_not_called()

    def test_invalid_detail_id_does_not_call_api(self):
        response = self.client.get(reverse("vulnerabilities:detail", args=["not-a-cve"]))
        self.assertEqual(response.status_code, 404)
        self.transport.return_value.open.assert_not_called()

    def test_api_error_is_safe_for_search_and_detail(self):
        self.transport.return_value.open.side_effect = URLError("secret-server-diagnostic")
        response = self.client.get(self.url, {"q": "Django"})
        self.assertContains(response, "temporarily unavailable", status_code=503)
        self.assertNotContains(response, "secret-server-diagnostic", status_code=503)
        self.assertEqual(response["Retry-After"], "30")
        cache.clear()
        response = self.client.get(reverse("vulnerabilities:detail", args=[CVE_ID]))
        self.assertContains(response, "temporarily unavailable", status_code=503)

    def test_missing_scores_and_dates_have_fallbacks(self):
        self.response.read.return_value = json.dumps(
            {"totalResults": 1, "vulnerabilities": [{"cve": {"id": CVE_ID}}]}
        ).encode()
        response = self.client.get(self.url, {"q": "Django"})
        self.assertContains(response, "CVSS score not available")
        self.assertContains(response, "Not provided")
        self.assertContains(response, "Description not available")

    def test_upstream_description_is_escaped(self):
        payload = copy.deepcopy(PAYLOAD)
        payload["vulnerabilities"][0]["cve"]["descriptions"][0]["value"] = (
            "<script>alert(1)</script>"
        )
        self.response.read.return_value = json.dumps(payload).encode()
        response = self.client.get(self.url, {"q": "Django"})
        self.assertContains(response, "&lt;script&gt;")
        self.assertNotContains(response, "<script>alert(1)</script>")

    def test_per_browser_limit_cannot_be_bypassed_by_forwarded_header(self):
        for _ in range(20):
            self.assertEqual(self.client.get(self.url, {"q": "Django"}).status_code, 200)
        response = self.client.get(self.url, {"q": "Django"}, HTTP_X_FORWARDED_FOR="other-ip")
        self.assertContains(response, "Request limit reached", status_code=429)
        self.assertEqual(response["Retry-After"], "60")
        self.transport.return_value.open.assert_called_once()

    def test_uncached_request_during_spacing_returns_retry_state(self):
        self.client.get(self.url, {"q": "Django"})
        response = self.client.get(self.url, {"q": "other"})
        self.assertContains(response, "Request limit reached", status_code=429)
        self.transport.return_value.open.assert_called_once()

    def test_post_routes_are_not_supported(self):
        self.assertEqual(self.client.post(self.url, {"q": "Django"}).status_code, 405)
        response = self.client.post(reverse("vulnerabilities:detail", args=[CVE_ID]))
        self.assertEqual(response.status_code, 405)
        self.transport.return_value.open.assert_not_called()

    def test_search_form_normalises_and_rejects_control_characters(self):
        form = SearchForm({"q": " cve-2021-44228 "})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["q"], CVE_ID)
        self.assertFalse(SearchForm({"q": "Django\nanything"}).is_valid())


class NVDMetadataTests(SimpleTestCase):
    def test_cvss_versions_preserve_source_and_version_specific_fields(self):
        from .metadata import metrics

        entries = metrics(
            {
                "cvssMetricV40": [
                    {
                        "source": "vendor@example.test",
                        "type": "Secondary",
                        "cvssData": {
                            "version": "4.0",
                            "baseScore": 8.7,
                            "attackRequirements": "PRESENT",
                            "userInteraction": "PASSIVE",
                            "vulnConfidentialityImpact": "HIGH",
                            "subAvailabilityImpact": "LOW",
                        },
                        "impactScore": 2,
                    }
                ],
                "cvssMetricV31": [
                    {"source": "vendor@example.test", "cvssData": {"baseScore": 7}},
                    {
                        "source": "nvd@nist.gov",
                        "type": "Primary",
                        "exploitabilityScore": 0,
                        "cvssData": {
                            "baseScore": 7,
                            "scope": "CHANGED",
                            "privilegesRequired": "LOW",
                        },
                    },
                ],
                "cvssMetricV30": [{"cvssData": {"baseScore": 5, "attackComplexity": "HIGH"}}],
                "cvssMetricV2": [
                    {
                        "cvssData": {"baseScore": 10, "authentication": "SINGLE"},
                        "userInteractionRequired": False,
                    }
                ],
            }
        )
        self.assertEqual([x["version"] for x in entries], ["4.0", "3.1", "3.1", "3.0", "2.0"])
        self.assertEqual(entries[1]["source"], "nvd@nist.gov")
        self.assertEqual(entries[1]["exploitability"], 0)
        self.assertEqual(entries[0]["access"][1]["value"], "Passive")
        self.assertEqual(
            [x["label"] for x in entries[0]["impacts"]], ["Vulnerable system", "Subsequent system"]
        )
        self.assertIsNone(entries[0]["impact"])
        self.assertEqual(entries[4]["severity"], "HIGH")
        self.assertEqual(entries[4]["access"][0]["label"], "Authentication")
        self.assertEqual(entries[4]["access"][1]["value"], "Not required")

    def test_configuration_tree_preserves_roles_negation_and_bounds(self):
        from .metadata import configurations, product_summary

        groups = configurations(
            [
                {
                    "operator": "AND",
                    "nodes": [
                        {
                            "operator": "OR",
                            "cpeMatch": [
                                {
                                    "criteria": r"cpe:2.3:a:example:kit\:pro:*:*:*:*:*:*:*:*",
                                    "vulnerable": True,
                                    "versionStartIncluding": "1.0",
                                    "versionEndExcluding": "2.0",
                                }
                            ],
                        },
                        {
                            "operator": "OR",
                            "cpeMatch": [
                                {
                                    "criteria": "cpe:2.3:o:example:platform:*:*:*:*:*:*:*:*",
                                    "vulnerable": False,
                                }
                            ],
                        },
                        {
                            "operator": "OR",
                            "negate": True,
                            "cpeMatch": [
                                {
                                    "criteria": "cpe:2.3:a:example:sibling:*:*:*:*:*:*:*:*",
                                    "vulnerable": True,
                                }
                            ],
                        },
                    ],
                }
            ]
        )
        group = groups[0]
        self.assertEqual(group["operator"], "AND")
        match = group["groups"][0]["matches"][0]
        self.assertEqual(match["product"], r"kit\:pro")
        self.assertEqual(
            match["bounds"],
            [
                {"label": "From, inclusive", "value": "1.0"},
                {"label": "Before, exclusive", "value": "2.0"},
            ],
        )
        self.assertIs(group["groups"][1]["matches"][0]["vulnerable"], False)
        self.assertTrue(group["groups"][2]["negate"])
        self.assertEqual(product_summary([], groups), [r"example kit\:pro"])

    def test_affected_status_ranges_and_ssvc_are_source_reported(self):
        from .metadata import affected_products, kev, references, ssvc, weakness_links

        products = affected_products(
            [
                {
                    "source": "cna@example.test",
                    "affectedData": [
                        {
                            "vendor": "Example",
                            "product": "Kit",
                            "defaultStatus": "unknown",
                            "versions": [
                                {
                                    "version": "1.0",
                                    "lessThanOrEqual": "1.9",
                                    "status": "affected",
                                    "versionType": "semver",
                                    "changes": [{"at": "1.5", "status": "unaffected"}],
                                }
                            ],
                        }
                    ],
                }
            ]
        )
        self.assertEqual(products[0]["source"], "cna@example.test")
        self.assertEqual(products[0]["default_status"], "unknown")
        interval = products[0]["versions"][0]
        self.assertEqual(interval["at_most"], "1.9")
        self.assertEqual(interval["changes"], [{"at": "1.5", "status": "unaffected"}])
        assessments = ssvc(
            {
                "ssvcV203": [
                    {
                        "source": "publisher",
                        "ssvcData": {
                            "version": "2.0.3",
                            "role": "CISA Coordinator",
                            "options": [{"exploitation": "active"}, {"technicalImpact": "total"}],
                        },
                    }
                ]
            }
        )
        self.assertEqual(assessments[0]["options"][0]["value"], "active")
        self.assertEqual(assessments[0]["decision"], "")
        self.assertEqual(
            kev({"cisaRequiredAction": "Apply the vendor update."})["action"],
            "Apply the vendor update.",
        )
        self.assertEqual(kev({"cisaExploitAdd": "bad date"}), {})
        self.assertEqual(
            weakness_links(["NVD-CWE-noinfo", "CWE-79"]),
            [{"id": "CWE-79", "url": "https://cwe.mitre.org/data/definitions/79.html"}],
        )
        self.assertEqual(
            [
                link["host"]
                for link in references(
                    [
                        {"url": "javascript:alert(1)"},
                        {"url": "https://example.test/patch", "tags": ["Patch"]},
                        {"url": "https://example.test/exploit", "tags": ["Exploit"]},
                    ]
                )
            ],
            ["example.test"],
        )

    def test_missing_and_malformed_enrichment_remains_optional(self):
        from .services import _record

        record = _record(
            {
                "cve": {
                    "id": CVE_ID,
                    "metrics": {
                        "cvssMetricV40": [
                            {"cvssData": {"baseScore": float("nan")}},
                            {"cvssData": {"baseScore": 10**400}},
                            {"cvssData": {"baseScore": 8, "version": "3.1"}},
                        ],
                        "ssvcV203": [{"ssvcData": None}],
                    },
                    "configurations": [None],
                    "affected": {},
                    "references": ["https://example.test"],
                }
            }
        )
        for key in ("metrics", "products", "configurations", "affected", "ssvc", "references"):
            self.assertEqual(record[key], [], key)
        self.assertEqual(record["metric"], {})
        self.assertEqual(record["kev"], {})
