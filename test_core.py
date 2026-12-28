import unittest

from evaldeck import compare_reports, evaluate


class EvaluationTests(unittest.TestCase):
    def test_exact_match_and_missing_output_count_in_denominator(self):
        cases=[{"id":"a","rules":{"exact":"yes"}},{"id":"b","rules":{"exact":"no"}}]
        report=evaluate(cases,[{"id":"a","output":"yes"}])
        self.assertEqual(report["pass_rate"],.5)
        self.assertEqual(report["coverage"],.5)
        self.assertEqual(report["failure_counts"]["missing_output"],1)

    def test_all_supported_rules(self):
        rules={"contains_all":["cat"],"forbidden":["dog"],"max_words":4,"json_keys":["animal"]}
        report=evaluate([{"id":"a","rules":rules}],[{"id":"a","output":'{"animal":"cat"}'}])
        self.assertEqual(report["pass_rate"],1)

    def test_invalid_json_and_missing_keys(self):
        for output in ('not json','[]','{"other":1}','{"x":NaN}'):
            with self.subTest(output=output):
                report=evaluate([{"id":"a","rules":{"json_keys":["x"]}}],[{"id":"a","output":output}])
                self.assertEqual(report["passed"],0)

    def test_multiple_failed_rules_are_reported(self):
        report=evaluate([{"id":"a","rules":{"contains_all":["cat"],"forbidden":["dog"],"max_words":1}}],
                        [{"id":"a","output":"dog dog"}])
        self.assertEqual(len(report["failure_counts"]),3)

    def test_unknown_duplicate_and_empty_ids_are_rejected(self):
        cases=[{"id":"a","rules":{"exact":"x"}}]
        for predictions in ([{"id":"z","output":"x"}], [{"id":"a","output":"x"}]*2,
                            [{"id":"","output":"x"}]):
            with self.assertRaises(ValueError):evaluate(cases,predictions)

    def test_malformed_rules_are_rejected(self):
        for rules in ({},{"made_up":1},{"max_words":True},{"contains_all":[]},{"exact":3}):
            with self.subTest(rules=rules),self.assertRaises(ValueError):
                evaluate([{"id":"a","rules":rules}],[])

    def test_invalid_latency_is_rejected(self):
        for latency in (-1,float("nan"),float("inf"),"fast"):
            with self.assertRaises(ValueError):
                evaluate([{"id":"a","rules":{"exact":"x"}}],
                         [{"id":"a","output":"x","latency_ms":latency}])

    def test_latency_percentile(self):
        cases=[{"id":str(i),"rules":{"exact":"x"}} for i in range(20)]
        predictions=[{"id":str(i),"output":"x","latency_ms":i+1} for i in range(20)]
        self.assertEqual(evaluate(cases,predictions)["latency_p95_ms"],19)

    def test_paired_regressions_even_when_aggregate_unchanged(self):
        cases=[{"id":"a","rules":{"exact":"x"}},{"id":"b","rules":{"exact":"x"}}]
        old=evaluate(cases,[{"id":"a","output":"x"},{"id":"b","output":"wrong"}])
        new=evaluate(cases,[{"id":"a","output":"wrong"},{"id":"b","output":"x"}])
        difference=compare_reports(old,new)
        self.assertEqual(difference["pass_rate_delta"],0)
        self.assertEqual(difference["regressions"],["a"])
        self.assertEqual(difference["improvements"],["b"])

    def test_mismatched_report_ids_are_rejected(self):
        with self.assertRaises(ValueError):
            compare_reports({"results":[{"id":"a","passed":True}]},
                            {"results":[{"id":"b","passed":True}]})

    def test_interval_bounds(self):
        for output in ("x","wrong"):
            report=evaluate([{"id":"a","rules":{"exact":"x"}}],[{"id":"a","output":output}])
            lower,upper=report["pass_rate_wilson_95"]
            self.assertTrue(0<=lower<=upper<=1)


if __name__ == "__main__":
    unittest.main()
