import { useState, useEffect } from 'react';

const TOC = [
  { id: 'getting-started', label: 'Getting Started' },
  { id: 'understanding-overlays', label: 'Understanding Options Overlays' },
  { id: 'how-the-model-works', label: 'How the Model Works' },
  { id: 'reading-the-pdf', label: 'Reading the PDF Report' },
  { id: 'strategy-types', label: 'Strategy Types Explained' },
  { id: 'tax-considerations', label: 'Tax Considerations' },
  { id: 'settings-reference', label: 'Settings Reference' },
  { id: 'glossary', label: 'Glossary of Terms' },
  { id: 'faq-tips', label: 'FAQ & Tips' },
];

export default function GuideTab() {
  const [activeSection, setActiveSection] = useState('getting-started');
  const [tocOpen, setTocOpen] = useState(false);

  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            setActiveSection(entry.target.id);
          }
        }
      },
      { rootMargin: '-80px 0px -70% 0px', threshold: 0 }
    );

    TOC.forEach(({ id }) => {
      const el = document.getElementById(id);
      if (el) observer.observe(el);
    });

    return () => observer.disconnect();
  }, []);

  const scrollTo = (id: string) => {
    const el = document.getElementById(id);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      setTocOpen(false);
    }
  };

  return (
    <div className="flex gap-8 max-w-7xl mx-auto relative">
      <button
        onClick={() => setTocOpen(!tocOpen)}
        className="lg:hidden fixed bottom-6 right-6 z-50 bg-blue-600 text-white p-3 rounded-full shadow-lg"
        aria-label="Toggle table of contents"
      >
        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
        </svg>
      </button>

      <nav
        className={`${
          tocOpen ? 'translate-x-0' : '-translate-x-full'
        } lg:translate-x-0 fixed lg:sticky top-0 lg:top-6 left-0 z-40 lg:z-auto w-64 h-screen lg:h-auto bg-white lg:bg-transparent shadow-xl lg:shadow-none p-6 lg:p-0 transition-transform lg:transition-none flex-shrink-0 overflow-y-auto`}
      >
        <h3 className="text-sm font-semibold text-slate-500 uppercase tracking-wider mb-3">User Guide</h3>
        <ul className="space-y-1">
          {TOC.map(({ id, label }) => (
            <li key={id}>
              <button
                onClick={() => scrollTo(id)}
                className={`w-full text-left text-sm px-3 py-1.5 rounded transition-colors ${
                  activeSection === id
                    ? 'bg-blue-50 text-blue-700 font-medium'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-800'
                }`}
              >
                {label}
              </button>
            </li>
          ))}
        </ul>
      </nav>

      {tocOpen && (
        <div className="fixed inset-0 bg-black/20 z-30 lg:hidden" onClick={() => setTocOpen(false)} />
      )}

      <article className="flex-1 min-w-0 space-y-12 pb-16">
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-8">
          <h1 className="text-2xl font-bold text-slate-900 mb-3">Options Overlay Analyzer User Guide</h1>
          <p className="text-slate-600 leading-relaxed">
            Options Overlay Analyzer generates institutional-grade, client-facing PDF reports for options overlay strategies on
            concentrated stock positions. It is designed for advisors and portfolio managers who need a clear, auditable view
            of risk, reward, probability, and tax considerations across common hedging and income overlays.
          </p>
          <p className="text-slate-600 leading-relaxed mt-2">
            The application is stateless: it does not persist inputs, results, or personally identifiable information (PII).
            Computations and PDFs are generated from the inputs provided in the session.
          </p>
        </div>

        <Section id="getting-started" title="Getting Started">
          <p>
            The workflow is designed to be straightforward: define the underlying position, enter the option legs exactly as
            traded (or intended), review the interactive payoff, and generate a PDF that uses the same computed results object
            used for charts and tables in the browser.
          </p>

          <H3>Step 1: Enter the equity position</H3>
          <ol className="list-decimal list-inside space-y-2 text-slate-600">
            <li><strong>Enter the ticker.</strong> Use the listed symbol for the underlying equity.</li>
            <li><strong>Enter shares held.</strong> Enter the number of shares in the concentrated position.</li>
            <li><strong>Enter cost basis per share.</strong> Used for gain/loss and tax impact estimates.</li>
            <li><strong>Purchase date (optional).</strong> Used for contextual tax discussion and holding period awareness. If omitted, the app will still compute tax scenarios based on the tax rates provided.</li>
            <li><strong>Optional overrides.</strong> You may override current stock price and dividend yield if you want to run a scenario different from the live market snapshot.</li>
          </ol>
          <Tip>
            If you are preparing a client report ahead of a trade, use the price override to reflect the reference price used in your recommendation. If you are documenting an executed trade, use the then-current price or the trade-date close, depending on your internal standards.
          </Tip>

          <H3>Step 2: Configure tax rates</H3>
          <p>
            The app supports configurable tax rates to produce pre-tax and after-tax estimates in a consistent, transparent manner.
          </p>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li><strong>Short-term capital gains (STCG).</strong> Default 37%.</li>
            <li><strong>Long-term capital gains (LTCG).</strong> Default 20%.</li>
            <li><strong>State tax rate.</strong> Default 5%.</li>
          </ul>
          <p>
            These rates are scenario inputs, not individualized tax advice. The PDF discloses assumptions and highlights
            common rule-based warnings (Section 1259 constructive sale and Qualified Covered Call tests).
          </p>

          <H3>Step 3: Add option legs</H3>
          <p>
            Enter each option leg as a separate line item, matching the economics of the trade. The strategy type is detected
            automatically based on the combination of legs and coverage ratios.
          </p>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li><strong>Type:</strong> Call or Put</li>
            <li><strong>Side:</strong> Long or Short</li>
            <li><strong>Strike:</strong> Strike price</li>
            <li><strong>Expiration:</strong> Expiration date</li>
            <li><strong>Contracts:</strong> Number of contracts</li>
            <li><strong>Premium per share:</strong> Executed premium (credit or debit) per underlying share</li>
            <li><strong>Implied volatility (IV):</strong> Used for Greeks and probability analysis</li>
          </ul>
          <Tip>
            One standard equity option contract typically represents 100 shares. Coverage ratios and overlay
            classification depend on shares held and the total notional covered by the option contracts entered.
          </Tip>
          <p>
            P&amp;L uses the premiums you enter (market premiums, not theoretical). If you are evaluating a
            prospective trade, use indicative premiums from your market source and keep the inputs consistent across legs.
          </p>

          <H3>Step 4: Review strategy classification and payoff</H3>
          <p>After legs are entered, the app classifies the strategy automatically. Use the interactive payoff chart to sanity check:</p>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li>Downside floor from long puts (if present)</li>
            <li>Upside cap from short calls (if present)</li>
            <li>Participation and convexity changes from combinations such as reverse collars</li>
            <li>Partial coverage effects when contracts do not cover 100% of shares</li>
          </ul>

          <H3>Step 5: Generate the PDF report</H3>
          <p>
            Generate the PDF once inputs look correct. The report is produced using the same computed results used for
            on-screen charts and tables, so the PDF and browser views remain consistent for a given snapshot.
          </p>
          <p>
            The PDF includes: position details, leg schedule, kink-aware payoff chart, scenario tables, key dates timeline,
            probabilities, Greeks, early exercise notes, Treasury yield curve chart, data sources methodology, and tax impact
            summary with warnings where triggered. Sequential strategies add ladder charts, rolloff tables, horizon summaries,
            and program-level metrics.
          </p>

          <H3>Step 6: Export CSV (optional)</H3>
          <p>
            Use CSV export to capture raw computation outputs for internal archiving, integration with your investment
            committee workflows, or further analysis.
          </p>
        </Section>

        <Section id="understanding-overlays" title="Understanding Options Overlays">
          <p>
            An options overlay is a set of option positions applied to an existing equity holding to modify the distribution
            of outcomes. Overlays are typically used to:
          </p>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li><strong>Reduce downside risk</strong> over a defined horizon</li>
            <li><strong>Generate income</strong> in exchange for capping upside or taking other risks</li>
            <li><strong>Shape exposure</strong> to meet a client's objectives (e.g., smoother outcomes, defined floors/caps)</li>
            <li><strong>Implement a program</strong> across time using staggered expirations (sequential overlays)</li>
          </ul>

          <H3>Payoff intuition: how overlays change outcomes</H3>
          <p>
            Options create <em>kinks</em> in payoff profiles at strikes. A long put adds downside convexity (it "turns on" when
            the stock falls below the put strike). A short call reduces upside participation above the call strike. Combining
            these can create defined ranges of outcomes, such as a collar with a downside floor and upside cap.
          </p>
          <p>
            The app's payoff charts are kink-aware and scaled to include all strikes and breakevens, because overlays often
            have key thresholds that are easy to miss on generic chart scaling.
          </p>

          <H3>Common building blocks</H3>
          <div className="space-y-3">
            <BuildingBlock title="Covered call (short call against shares)">
              Sells upside above the strike in exchange for premium today. This tends to increase income but introduces an opportunity cost in strong rallies.
            </BuildingBlock>
            <BuildingBlock title="Protective put (long put against shares)">
              Buys downside protection, typically financed by cash or by pairing with call sales (a collar). This reduces downside risk but can be expensive in high volatility environments.
            </BuildingBlock>
            <BuildingBlock title="Collar (long put plus short call)">
              Pairs protection with income. The call premium may partially or fully fund the put depending on strikes and implied volatility.
            </BuildingBlock>
            <BuildingBlock title="Reverse collar (short put plus long call)">
              A bullish enhancement structure that increases upside participation but commits the investor to buy more shares (or take downside exposure) below the put strike.
            </BuildingBlock>
          </div>

          <H3>Why partial coverage matters</H3>
          <p>
            A "partial" overlay covers less than 100% of the shares. This is common when liquidity or position size makes full coverage inefficient,
            clients want some protection or income but retain more participation, or operational constraints limit contract sizing.
          </p>
          <p>
            Partial overlays create blended outcomes: part of the position behaves like the overlay and the remainder behaves
            like unhedged stock. The report makes coverage explicit and shows aggregate metrics that incorporate this blend.
          </p>

          <H3>Sequential overlays: program design across time</H3>
          <p>Sequential overlays use multiple layers with different expirations. The intent is usually to:</p>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li>Reduce timing risk by spreading expirations across multiple dates</li>
            <li>Align protection or income with known liquidity windows or client constraints</li>
            <li>Build a repeatable program rather than a single "one-off" trade</li>
          </ul>

          <H3>Plain-language examples</H3>
          <div className="space-y-3">
            <Example title="Collar">
              Own 10,000 shares. Buy a put with strike 90 and sell a call with strike 110.
              If the stock falls below 90, the put begins offsetting losses. If the stock rises above 110, gains above 110 are
              given up. Between 90 and 110, the investor participates in stock moves (subject to net premium).
            </Example>
            <Example title="Covered call">
              Own shares and sell a call with strike 110. You receive premium today.
              If the stock finishes above 110 at expiration, your upside is capped above 110. If it finishes below 110, you
              keep the premium and remain exposed to downside like a stockholder.
            </Example>
            <Example title="Protective put">
              Own shares and buy a put with strike 90. You pay premium. If the stock
              drops below 90, the put offsets losses. Upside is not capped, but you spent premium for protection.
            </Example>
          </div>
        </Section>

        <Section id="how-the-model-works" title="How the Model Works">
          <p>
            The app separates two concepts: (1) observed market economics and realized premium inputs used for P&amp;L and (2)
            model-based sensitivity and probability measures used for risk interpretation.
          </p>

          <H3>Pricing and payoffs</H3>
          <p>
            The payoff and scenario P&amp;L calculations use the <strong>actual premiums you enter</strong> for each leg. This
            is critical because advisors typically need the report to reflect executable economics rather than a purely
            theoretical model price.
          </p>

          <H3>Greeks and probability using Black-Scholes with dividends</H3>
          <p>
            Greeks and probability calculations use the Black-Scholes framework with a <strong>continuous dividend yield</strong>.
            Black-Scholes provides a closed-form method to estimate how option values respond to changes in key inputs and to
            produce risk-neutral probability estimates in a consistent way across legs.
          </p>
          <p>In this app, Black-Scholes is used for:</p>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li><strong>Delta:</strong> sensitivity to stock price changes</li>
            <li><strong>Gamma:</strong> rate of change of delta with respect to stock price</li>
            <li><strong>Vega:</strong> sensitivity to implied volatility (reported per 1% vol change)</li>
            <li><strong>Theta:</strong> time decay (reported daily)</li>
            <li><strong>Probability metrics:</strong> probability of finishing above or below key strikes under risk-neutral assumptions</li>
          </ul>
          <Tip>
            Risk-neutral probabilities are not forecasts. They are a standardized way to translate
            implied volatility and time into a distribution of terminal outcomes consistent with no-arbitrage pricing.
          </Tip>

          <H3>Implied volatility (IV): dual-mode sourcing</H3>
          <p>Implied volatility is central to Greeks and probability. The app supports dual-mode sourcing:</p>
          <ul className="list-disc list-inside space-y-2 text-slate-600">
            <li><strong>During market hours.</strong> The app uses implied volatility sourced from Yahoo Finance as a practical market reference.</li>
            <li><strong>After hours.</strong> The app uses a <strong>bisection solver</strong> to infer implied volatility from the option's premium, with a Yahoo IV fallback. Bisection is a robust numerical method that searches for the volatility that makes the Black-Scholes model price match the observed premium.</li>
          </ul>
          <p>
            Market hours are detected via the NYSE calendar to avoid assuming that "after 4pm" always means "closed" (holidays
            and special sessions exist).
          </p>

          <H3>Risk-free rate: Treasury yield curve interpolation</H3>
          <p>
            The risk-free rate is always derived from the live US Treasury yield curve. For each option leg, the app computes
            the time to expiration and <strong>interpolates</strong> the Treasury curve to match that maturity as closely as possible.
          </p>
          <Tip>
            Different expirations correspond to different points on the yield curve. Using a single flat rate
            can distort Greeks and probability when expirations vary materially. Interpolation provides a more maturity-consistent
            input for each leg.
          </Tip>

          <H3>Dividend yield</H3>
          <p>
            Dividend yield affects call and put valuations and the early exercise incentive for American-style options. The app
            uses a continuous dividend yield in Black-Scholes calculations and allows an optional override for scenario analysis.
          </p>

          <H3>Greeks: what the app reports</H3>
          <div className="space-y-2">
            <BuildingBlock title="Per-leg Greeks">
              Useful for understanding which legs dominate risk and which are likely to change quickly with price or volatility.
            </BuildingBlock>
            <BuildingBlock title="Aggregate Greeks">
              Summed across legs to show program-level sensitivity.
            </BuildingBlock>
            <BuildingBlock title="Vega scaling">
              Reported per 1% volatility change to make it more directly interpretable (e.g., how much option value changes if implied vol moves from 30% to 31%).
            </BuildingBlock>
            <BuildingBlock title="Theta scaling">
              Reported as daily decay. Theta can be positive or negative depending on net option position.
            </BuildingBlock>
          </div>

          <H3>Model limitations and practical interpretation</H3>
          <p>
            Black-Scholes is widely used but relies on simplifying assumptions (e.g., lognormal returns, constant volatility).
            In real markets, volatility changes, skew exists, and discrete dividends may matter. The app's objective is
            consistency, transparency, and institutional communication quality rather than claiming a perfect representation of
            all microstructure effects.
          </p>
          <Tip>
            Treat Greeks and probabilities as sensitivities and standardized metrics for comparing
            overlays rather than as precise forecasts of realized outcomes.
          </Tip>
        </Section>

        <Section id="reading-the-pdf" title="Reading the PDF Report">
          <p>
            The PDF is designed to support client discussions and internal review. This section walks through each page and how
            to interpret the tables, charts, and warnings.
          </p>

          <H3>Page 1: Position and leg schedule</H3>
          <p>Page 1 summarizes the underlying position and the overlay structure:</p>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li><strong>Position details:</strong> ticker, shares, reference price, cost basis, dividend yield assumptions</li>
            <li><strong>Strategy classification:</strong> automatically detected strategy type, plus coverage ratio information</li>
            <li><strong>Leg schedule:</strong> each leg with strike, expiration, contracts, premium, implied vol, and per-leg metrics</li>
          </ul>
          <p>How to use it:</p>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li>Confirm the classification matches intent (e.g., collar vs covered call)</li>
            <li>Confirm coverage ratios (full vs partial) align with share count and contracts</li>
            <li>Confirm premiums are entered in the correct direction (credit vs debit)</li>
            <li>Check implied vol inputs for reasonableness, especially for off-hours scenario runs</li>
          </ul>

          <H3>Page 2: Payoff chart and scenario analysis</H3>
          <p>
            The payoff chart visualizes terminal outcomes at expiration based on the overlay legs and the share position.
            The chart includes all strikes and breakevens using kink-aware scaling.
          </p>
          <ul className="list-disc list-inside space-y-2 text-slate-600">
            <li><strong>Floor region.</strong> If long puts are present, losses below the put strike will be reduced. The degree of floor depends on strike, premiums, and coverage.</li>
            <li><strong>Cap region.</strong> If short calls are present, gains above the call strike are reduced or eliminated for the covered portion of shares.</li>
            <li><strong>Breakevens.</strong> Net premiums change breakevens. A net debit requires a higher price to break even; a net credit lowers the breakeven.</li>
            <li><strong>Partial overlays.</strong> The payoff is a blend of overlaid and unhedged shares; the chart reflects the aggregate.</li>
          </ul>

          <H3>Page 3: Timeline and probability analysis</H3>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li><strong>Key dates timeline:</strong> expirations, key milestones, and relevant schedule items</li>
            <li><strong>Probability analysis:</strong> probability of finishing above or below each strike under a risk-neutral distribution</li>
          </ul>
          <p>How to interpret probabilities:</p>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li>They reflect implied volatility and time, not a fundamental forecast</li>
            <li>Higher IV increases the probability of reaching distant strikes (in both directions)</li>
            <li>Longer time increases the probability of extreme outcomes</li>
          </ul>

          <H3>Page 4: Greeks and early exercise considerations</H3>
          <p>
            The Greeks table includes per-leg and aggregate sensitivities: Delta, Gamma, Vega, and Theta. This page is
            typically most useful for internal review and risk oversight.
          </p>
          <ul className="list-disc list-inside space-y-2 text-slate-600">
            <li><strong>Delta (directional exposure).</strong> Covered calls generally reduce delta above the call strike. Puts can reduce effective delta in downside regions.</li>
            <li><strong>Gamma (convexity).</strong> Long options add gamma; short options remove gamma. Low net gamma generally means exposure changes more linearly with price moves.</li>
            <li><strong>Vega (volatility exposure).</strong> Long puts/calls typically benefit from rising vol; short options are typically harmed by rising vol.</li>
            <li><strong>Theta (time decay).</strong> Short options tend to have positive theta; long options tend to have negative theta. Net theta helps explain whether the overlay "earns" decay over time.</li>
          </ul>
          <p>
            Early exercise considerations highlight conditions where American-style options might be exercised early, often
            around dividends for in-the-money calls.
          </p>

          <H3>Page 5: Treasury yield curve and methodology</H3>
          <p>
            Shows the Treasury yield curve used to derive risk-free rates and includes data sources and methodology disclosure.
            This page supports auditability and consistent internal review.
          </p>

          <H3>Page 6: Tax impact summary and warnings</H3>
          <p>
            The tax impact table uses the rates you enter (STCG, LTCG, State) to estimate pre-tax and after-tax outcomes for
            net premium and best/worst case total P&amp;L. Warnings for Section 1259 and QCC appear if the leg structure
            triggers the configured thresholds.
          </p>

          <H3>Sequential strategy additions</H3>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li><strong>Protection/Income ladder chart:</strong> scatter plot showing strike levels across expirations</li>
            <li><strong>Rolloff table:</strong> how coverage or income changes as layers expire</li>
            <li><strong>Horizon-by-horizon analysis:</strong> P&amp;L scenarios and probabilities at each expiration</li>
            <li><strong>Program-level metrics:</strong> aggregate view across all layers</li>
          </ul>
        </Section>

        <Section id="strategy-types" title="Strategy Types Explained">
          <p>
            The app recognizes 10 strategy types. Detection is automatic based on the legs entered and coverage ratios.
          </p>

          <StrategyCard name="Collar" description="Long put + short call, fully covering shares.">
            Classic downside protection with capped upside. The put provides a floor while the short call generates premium that can partially or fully offset the put cost. Best for investors who want defined outcomes in both directions.
          </StrategyCard>
          <StrategyCard name="Partial Collar" description="Long put + short call, partial coverage.">
            Same structure as a collar but covering less than 100% of shares. Creates a blended outcome where part of the position is protected and the remainder behaves like unhedged stock.
          </StrategyCard>
          <StrategyCard name="Covered Call" description="Short call only, fully covering shares.">
            Income generation strategy that sells upside above the call strike. The premium received provides a small buffer against downside but does not create a floor. Best for moderately bullish or neutral views.
          </StrategyCard>
          <StrategyCard name="Partial Covered Call" description="Short call, partial coverage.">
            Sells calls against a portion of shares, allowing more upside participation on the uncovered portion while generating income on the covered portion.
          </StrategyCard>
          <StrategyCard name="Protective Put" description="Long put only, no calls.">
            Pure downside protection. The investor pays premium for a floor without capping upside. Most expensive form of protection but preserves full upside participation.
          </StrategyCard>
          <StrategyCard name="Reverse Collar" description="Short put + long call.">
            Bullish enhancement that increases upside participation via a long call, funded by selling a put. Commits the investor to additional downside exposure below the put strike.
          </StrategyCard>
          <StrategyCard name="Sequential Collar Overlay" description="Multiple collar layers at different expirations.">
            Time-staggered protection program. Multiple collars with different expirations create a rolling hedge that reduces timing concentration. The PDF includes ladder charts, rolloff tables, and horizon-specific analysis.
          </StrategyCard>
          <StrategyCard name="Sequential Covered Call" description="Multiple covered call layers at different expirations.">
            Time-staggered income program. Multiple call sales across different expirations create a rolling income strategy. Includes income ladder, rolloff analysis, and per-horizon scenarios.
          </StrategyCard>
          <StrategyCard name="Partial Sequential Covered Call" description="Sequential calls with partial coverage.">
            Like a Sequential Covered Call but with less than 100% coverage, allowing more upside participation while still generating periodic income.
          </StrategyCard>
          <StrategyCard name="Custom Strategy" description="Any combination that doesn't match standard patterns.">
            Catch-all for non-standard leg combinations. The payoff chart and full analysis are still generated; only the classification label differs.
          </StrategyCard>
        </Section>

        <Section id="tax-considerations" title="Tax Considerations">
          <H3>Section 1259: Constructive sale</H3>
          <p>
            Section 1259 of the Internal Revenue Code treats certain hedging transactions as constructive sales. When a long
            put's strike is close enough to the current price to effectively eliminate both upside and downside risk, the IRS may
            treat this as a sale for tax purposes, potentially triggering capital gains.
          </p>
          <p>
            The app triggers a Section 1259 warning when the downside protection percentage (the gap between the current price
            and the put strike) falls below the configured threshold (default: 7.5%). This is a simplified test and should prompt
            review with a tax advisor.
          </p>

          <H3>Qualified Covered Call (QCC)</H3>
          <p>
            The tax code provides special treatment for "qualified" covered calls. If a covered call meets certain criteria, it
            generally does not trigger constructive sale treatment. However, calls that are too deep in-the-money or too
            short-dated may not qualify.
          </p>
          <p>The app checks two conditions:</p>
          <ul className="list-disc list-inside space-y-1 text-slate-600">
            <li><strong>ITM threshold:</strong> If the call strike is more than the configured percentage in-the-money (default: 5%), a warning is triggered</li>
            <li><strong>DTE threshold:</strong> If the call has fewer than the configured days to expiration (default: 30 days), a warning is triggered</li>
          </ul>
          <Tip>
            Tax warnings are prompts for further review, not definitive tax advice. Always consult a tax advisor for client-specific situations, especially with large appreciated positions.
          </Tip>

          <H3>Tax impact estimates in the PDF</H3>
          <p>
            The PDF includes a Tax Impact Summary table that estimates pre-tax and after-tax outcomes using the configured
            rates. Premium income is typically taxed as short-term capital gains. Stock gains depend on holding period.
            These are simplified estimates for discussion purposes.
          </p>
        </Section>

        <Section id="settings-reference" title="Settings Reference">
          <SettingItem name="Constructive Sale Threshold" defaultVal="7.5%">
            The downside protection percentage that triggers a Section 1259 warning. A lower threshold means the warning triggers
            when the put strike is closer to the current price.
          </SettingItem>
          <SettingItem name="QCC ITM Threshold" defaultVal="5%">
            The in-the-money percentage for Qualified Covered Call warnings. Calls deeper ITM than this trigger a warning.
          </SettingItem>
          <SettingItem name="QCC DTE Threshold" defaultVal="30 days">
            The minimum days to expiration for QCC compliance. Calls with fewer DTE than this trigger a warning.
          </SettingItem>
          <SettingItem name="Timezone" defaultVal="Pacific (PT)">
            Controls the timezone used for timestamps in generated PDFs. Options include Hawaii, Alaska, Pacific, Mountain, Central, and Eastern.
          </SettingItem>
          <SettingItem name="Dividend Yield Override" defaultVal="Off (auto-fetched)">
            When enabled, overrides the dividend yield fetched from Yahoo Finance. Useful when Yahoo's data is stale or unreliable.
          </SettingItem>
          <SettingItem name="Tax Rates (STCG / LTCG / State)" defaultVal="37% / 20% / 5%">
            Used for the Tax Impact Summary in the PDF. These are scenario inputs, not individualized tax advice.
          </SettingItem>
        </Section>

        <Section id="glossary" title="Glossary of Terms">
          <div className="grid gap-3">
            <GlossaryItem term="Black-Scholes" definition="A closed-form model for pricing European-style options, used here for Greeks and probability calculations with continuous dividend yield." />
            <GlossaryItem term="Collar" definition="A strategy combining a long put and short call to create a defined floor and cap on the position." />
            <GlossaryItem term="Constructive Sale" definition="A tax concept (Section 1259) where hedging positions that substantially eliminate risk may be treated as a sale for tax purposes." />
            <GlossaryItem term="Cost Basis" definition="The original purchase price per share, used for gain/loss and tax calculations." />
            <GlossaryItem term="Coverage Ratio" definition="The percentage of shares covered by option contracts. Full coverage = contracts * 100 / shares." />
            <GlossaryItem term="Delta" definition="The sensitivity of an option's price to a $1 change in the underlying stock price." />
            <GlossaryItem term="DTE" definition="Days to expiration. The number of calendar days until an option expires." />
            <GlossaryItem term="Gamma" definition="The rate of change of delta per $1 change in the underlying stock price." />
            <GlossaryItem term="Greeks" definition="Sensitivity measures (Delta, Gamma, Vega, Theta) that describe how option values change with market inputs." />
            <GlossaryItem term="Implied Volatility (IV)" definition="The market's expectation of future price variability, backed out from the option's premium using a pricing model." />
            <GlossaryItem term="ITM (In-the-Money)" definition="A call is ITM when the stock price is above the strike; a put is ITM when the stock price is below the strike." />
            <GlossaryItem term="Kink" definition="A point on the payoff chart where the slope changes, typically at a strike price where an option begins or stops providing economic value." />
            <GlossaryItem term="Net Premium" definition="Total premium received minus total premium paid across all legs. Positive = net credit; negative = net debit." />
            <GlossaryItem term="OTM (Out-of-the-Money)" definition="A call is OTM when the stock price is below the strike; a put is OTM when the stock price is above the strike." />
            <GlossaryItem term="Overlay" definition="Option positions layered on top of an existing equity holding to modify the risk/return profile." />
            <GlossaryItem term="QCC" definition="Qualified Covered Call. A covered call that meets IRS criteria to avoid constructive sale treatment." />
            <GlossaryItem term="Risk-Neutral Probability" definition="A probability derived from option pricing models that reflects market-implied likelihoods, not real-world forecasts." />
            <GlossaryItem term="Sequential Overlay" definition="Multiple option layers with staggered expirations creating a time-diversified program." />
            <GlossaryItem term="Theta" definition="The daily time decay of an option's value, all else equal." />
            <GlossaryItem term="Treasury Yield Curve" definition="The relationship between US Treasury yields and maturities, used to derive risk-free rates for option pricing." />
            <GlossaryItem term="Vega" definition="The sensitivity of an option's price to a 1% change in implied volatility." />
          </div>
        </Section>

        <Section id="faq-tips" title="FAQ & Tips">
          <FaqItem question="Why does the app use market premiums instead of theoretical prices for P&L?">
            Advisors need reports that reflect actual or indicative economics. Model prices may differ from executable
            levels due to bid-ask spreads, skew, and term structure effects. Using entered premiums ensures the P&amp;L
            section matches what the client will actually experience.
          </FaqItem>
          <FaqItem question="How should I interpret the probability metrics?">
            They are risk-neutral probabilities: standardized metrics derived from implied volatility and time.
            They are useful for comparing strategies and framing relative likelihood, but are not forecasts.
            Higher IV and longer time both widen the distribution of terminal outcomes.
          </FaqItem>
          <FaqItem question="When should I use the dividend yield override?">
            Use it when Yahoo's dividend data appears stale or when you want to model a specific yield scenario.
            Dividend yield affects put/call pricing and early exercise incentives.
          </FaqItem>
          <FaqItem question="Should I be concerned about Section 1259 or QCC warnings?">
            Treat warnings as prompts for review. They are threshold-based and intended to surface common issues that may merit
            deeper analysis for large appreciated positions or specific client circumstances.
          </FaqItem>
          <FaqItem question="What are best practices for building a client-facing report?">
            <ul className="list-disc list-inside space-y-1 text-slate-600 mt-2">
              <li>Use a consistent reference price aligned to your recommendation or execution timestamp</li>
              <li>Confirm coverage ratios match the client's share count and contract sizing</li>
              <li>Use scenario tables to frame outcomes at meaningful levels</li>
              <li>For dividend payers, review early exercise and assignment considerations</li>
              <li>Document tax warnings and escalation steps when triggered</li>
            </ul>
          </FaqItem>
          <FaqItem question="How should I use the app for sequential strategies?">
            <ul className="list-disc list-inside space-y-1 text-slate-600 mt-2">
              <li>Use staggered expirations to reduce timing concentration</li>
              <li>Review the ladder chart to ensure strike levels are coherent across horizons</li>
              <li>Use the rolloff table to understand how protection or income changes as layers expire</li>
              <li>Focus client discussion on horizon-by-horizon outcomes and program intent</li>
            </ul>
          </FaqItem>
          <FaqItem question="Does the app store any client data?">
            No. The app is stateless and does not persist inputs, results, or PII. PDFs reflect the data entered in the current
            session and include timezone-aware timestamps.
          </FaqItem>
          <FaqItem question="What if the strategy is classified as Custom Strategy but I expected a standard label?">
            Confirm leg inputs (type, side, strike, expiration, contracts) and coverage ratios. If the legs deviate from a
            standard template (e.g., unusual ratios, mixed expirations, additional legs), classification may fall back to Custom
            Strategy. The payoff chart and leg schedule remain the primary economic truth.
          </FaqItem>
          <FaqItem question="How can I validate results internally?">
            <ul className="list-disc list-inside space-y-1 text-slate-600 mt-2">
              <li>Export the CSV and reconcile key fields (premium, strikes, expirations, coverage)</li>
              <li>Cross-check per-leg Greeks against an external tool using the same IV and rate inputs</li>
              <li>Confirm the Treasury curve and interpolation are reasonable for the expirations used</li>
            </ul>
          </FaqItem>
        </Section>

        <div className="bg-slate-100 rounded-xl border border-slate-200 p-6 text-sm text-slate-500 italic">
          For internal governance: treat this guide and the generated PDFs as decision-support materials. Always review
          strategy economics, operational constraints, and tax implications in the context of client-specific facts and your
          firm's policies before implementation.
        </div>
      </article>
    </div>
  );
}

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} className="bg-white rounded-xl shadow-sm border border-slate-200 p-8 scroll-mt-20">
      <h2 className="text-xl font-bold text-slate-900 mb-4 pb-2 border-b border-slate-100">{title}</h2>
      <div className="space-y-4 text-slate-600 leading-relaxed">{children}</div>
    </section>
  );
}

function H3({ children }: { children: React.ReactNode }) {
  return <h3 className="text-base font-semibold text-slate-800 mt-6 mb-2">{children}</h3>;
}

function Tip({ children }: { children: React.ReactNode }) {
  return (
    <div className="bg-blue-50 border-l-4 border-blue-400 px-4 py-3 rounded-r-lg text-sm text-blue-800">
      {children}
    </div>
  );
}

function BuildingBlock({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="bg-slate-50 rounded-lg p-4 border border-slate-100">
      <p className="font-medium text-slate-800 text-sm mb-1">{title}</p>
      <p className="text-sm text-slate-600">{children}</p>
    </div>
  );
}

function Example({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="bg-amber-50 border-l-4 border-amber-300 px-4 py-3 rounded-r-lg">
      <p className="font-medium text-amber-900 text-sm mb-1">{title}</p>
      <p className="text-sm text-amber-800">{children}</p>
    </div>
  );
}

function StrategyCard({ name, description, children }: { name: string; description: string; children: React.ReactNode }) {
  return (
    <div className="bg-slate-50 rounded-lg p-4 border border-slate-100 mt-3">
      <p className="font-semibold text-slate-800">{name}</p>
      <p className="text-sm text-slate-500 mb-2">{description}</p>
      <p className="text-sm text-slate-600">{children}</p>
    </div>
  );
}

function SettingItem({ name, defaultVal, children }: { name: string; defaultVal: string; children: React.ReactNode }) {
  return (
    <div className="bg-slate-50 rounded-lg p-4 border border-slate-100 mt-3">
      <div className="flex items-baseline justify-between gap-4 mb-1">
        <p className="font-medium text-slate-800 text-sm">{name}</p>
        <span className="text-xs text-slate-400 shrink-0">Default: {defaultVal}</span>
      </div>
      <p className="text-sm text-slate-600">{children}</p>
    </div>
  );
}

function GlossaryItem({ term, definition }: { term: string; definition: string }) {
  return (
    <div className="flex gap-3 py-2 border-b border-slate-100 last:border-0">
      <span className="font-medium text-slate-800 text-sm w-48 shrink-0">{term}</span>
      <span className="text-sm text-slate-600">{definition}</span>
    </div>
  );
}

function FaqItem({ question, children }: { question: string; children: React.ReactNode }) {
  return (
    <div className="border-b border-slate-100 pb-4 mt-4 last:border-0">
      <p className="font-medium text-slate-800 text-sm mb-2">{question}</p>
      <div className="text-sm text-slate-600">{children}</div>
    </div>
  );
}
