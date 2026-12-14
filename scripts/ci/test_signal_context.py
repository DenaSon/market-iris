import copy
import unittest

import signal_context as ctx


def fixture():
    native = dict(run_id="fixture-run", symbol="XAUUSD_o", fast_ema=9, slow_ema=21,
                  execution_enabled=True, window="wf-forward-01", model="every_tick_generated",
                  scenario="baseline", first_tick_server_time="2025-06-02 00:00:00",
                  last_tick_server_time="2025-06-02 12:00:00")
    asof = 1748822400  # 2025-06-02 00:00:00 in native calendar representation
    bar = asof - 900
    row = dict(run_id=native["run_id"], bar_time=str(bar), decision_time=str(asof),
               signal_id=f'XAUUSD_o:PERIOD_M15:{bar}:ema-cross-v1:9:21:14',
               action="BUY", signal_reason="BULLISH_EMA_CROSS", outcome="CONFIRMED",
               outcome_reason="", deal="2", quote_status="READY", bid="3300", ask="3300.2",
               fast_ema="3300", slow_ema="3299", signal_atr="4")
    for tf, duration in ctx.PERIODS.items():
        row[tf+"_status"] = "READY"
        features = dict(bar=str(asof-duration), open="3300", high="3305", low="3295", close="3302",
                        ema20="3301", ema20_previous="3300", atr14="5", adx14="25",
                        plus_di="30", minus_di="20", prior_high20="3310", prior_low20="3280")
        row.update({tf+"_"+k:v for k,v in features.items()})
    counts = [dict(run_id=native["run_id"], rows="1", buy="1", sell="0", none="0", pending_warnings="0")]
    fills = [dict(deal="2", side="buy")]
    return native, [row], counts, fills


class SignalContextTests(unittest.TestCase):
    def test_complete_native_context(self):
        report, signature = ctx.validate(*fixture())
        self.assertEqual(report["entry_fills"], 1)
        self.assertEqual(report["ready"], dict(quote=1,m15=1,h1=1,h4=1))
        self.assertEqual(report["outcomes"], {"CONFIRMED":1})
        self.assertEqual(len(signature), 1)

    def test_schema_matches_native_columns(self):
        _, rows, counts, _ = fixture()
        self.assertEqual(set(rows[0]), set(ctx.FIELDS))
        self.assertEqual(set(counts[0]), set(ctx.COUNTS))
        self.assertEqual(len(ctx.FIELDS), 57)

    def test_missing_rows_rejected(self):
        n,r,c,f = fixture()
        c[0]["rows"]="2"
        with self.assertRaisesRegex(ValueError,"Incomplete context"):
            ctx.validate(n,r,c,f)

    def test_stale_count_and_action_totals(self):
        n,r,c,f = fixture()
        c[0]["run_id"]="old"
        with self.assertRaisesRegex(ValueError,"stale"):
            ctx.validate(n,r,c,f)
        c[0].update(run_id=n["run_id"], buy="0")
        with self.assertRaisesRegex(ValueError,"counts differ"):
            ctx.validate(n,r,c,f)

    def test_duplicate_bar_rejected(self):
        n,r,c,f = fixture()
        c[0].update(rows="2", buy="2")
        with self.assertRaisesRegex(ValueError,"duplicate"):
            ctx.validate(n,r+[copy.deepcopy(r[0])],c,f)

    def test_no_lookahead(self):
        for tf in ctx.PERIODS:
            n,r,c,f = fixture()
            r[0][tf+"_bar"] = r[0]["decision_time"]
            with self.subTest(tf=tf), self.assertRaisesRegex(ValueError,"Unclosed"):
                ctx.validate(n,r,c,f)

    def test_wrong_signal_identity_and_outcome(self):
        for field, value, message in (("signal_id","wrong","identity"),
                                      ("outcome","PENDING","unfinished"),
                                      ("signal_reason","NO_EMA_CROSS","action/reason")):
            n,r,c,f = fixture()
            r[0][field]=value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError,message):
                ctx.validate(n,r,c,f)

    def test_wrong_fill_link_and_unlinked_fill(self):
        n,r,c,f = fixture()
        f[0]["side"]="sell"
        with self.assertRaisesRegex(ValueError,"fill link"):
            ctx.validate(n,r,c,f)
        f[0]["side"]="buy"
        f.append(dict(deal="3",side="sell"))
        with self.assertRaisesRegex(ValueError,"fill missing"):
            ctx.validate(n,r,c,f)

    def test_blocked_signal_reason(self):
        n,r,c,_ = fixture()
        r[0].update(outcome="BLOCKED",outcome_reason="ACCOUNT_HAS_EXPOSURE",deal="0")
        result,_ = ctx.validate(n,r,c,[])
        self.assertEqual(result["blocked_reasons"],{"ACCOUNT_HAS_EXPOSURE":1})
        r[0]["outcome_reason"]=""
        with self.assertRaisesRegex(ValueError,"Missing execution rejection"):
            ctx.validate(n,r,c,[])

    def test_signal_only_and_no_signal(self):
        n,r,c,_ = fixture()
        n["execution_enabled"]=False
        r[0].update(outcome="SIGNAL_ONLY",deal="0")
        result,_=ctx.validate(n,r,c,[])
        self.assertEqual(result["outcomes"],{"SIGNAL_ONLY":1})
        r[0].update(action="NONE",signal_reason="NO_EMA_CROSS",outcome="NO_SIGNAL")
        c[0].update(buy="0",none="1")
        result,_=ctx.validate(n,r,c,[])
        self.assertEqual(result["outcomes"],{"NO_SIGNAL":1})

    def test_invalid_missing_higher_context(self):
        n,r,c,f=fixture()
        r[0]["h4_status"]="UNAVAILABLE"
        with self.assertRaisesRegex(ValueError,"Invalid missing context"):
            ctx.validate(n,r,c,f)
        for k in ctx.FEATURES:
            r[0]["h4_"+k]=""
        with self.assertRaisesRegex(ValueError,"No usable higher-timeframe"):
            ctx.validate(n,r,c,f)
        # One missing snapshot is explicit, rather than a numeric zero.
        self.assertFalse(ctx.feature(r[0],"h4",int(r[0]["decision_time"]),int(r[0]["bar_time"])))

    def test_invalid_quote_and_features(self):
        for field,value,message in (("ask","3299","Invalid decision quote"),
                                    ("h1_adx14","101","Invalid context feature"),
                                    ("m15_low","0","Invalid context feature")):
            n,r,c,f=fixture()
            r[0][field]=value
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,message):
                ctx.validate(n,r,c,f)

    def test_outside_native_tick_window(self):
        n,r,c,f=fixture()
        n["first_tick_server_time"]="2025-06-02 00:00:01"
        with self.assertRaisesRegex(ValueError,"Stale"):
            ctx.validate(n,r,c,f)


if __name__ == "__main__":
    unittest.main()
