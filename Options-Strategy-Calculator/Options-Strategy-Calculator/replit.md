# Options Overlay Analyzer

## Overview
This project is a single-user web application designed to generate client-facing materials for options overlays, specifically focusing on concentrated positions. Its primary function is to produce a polished PDF report, with an optional CSV export. The application is stateless, ensuring no Personally Identifiable Information (PII) is persisted. The core purpose is to provide sophisticated analysis and reporting for financial strategies involving options.

## User Preferences
I prefer clear and concise communication. When making changes, please prioritize iterative development and ask for confirmation before implementing major architectural shifts. Ensure that explanations of complex financial concepts are accessible and avoid overly technical jargon where simpler language suffices.

## System Architecture
The application follows a client-server architecture:
- **Frontend**: Built with React and TypeScript, utilizing Vite for tooling, Tailwind CSS v4 for styling, and Recharts for interactive data visualization.
- **Backend**: Developed with Python FastAPI, which serves both the API endpoints and the static frontend build.
- **PDF Generation**: Reports are generated using ReportLab, embedding charts created with Matplotlib as PNGs.
- **Stateless Design**: The application is entirely stateless, with no database. All session-specific data is stored in the browser's state.
- **Key Design Decisions**:
    - **Pricing Model**: Black-Scholes model is used for all Greeks calculations, incorporating continuous dividend yield. Vega is reported per 1% volatility change.
    - **Risk-Free Rate**: Treasury yield curve interpolation is always used to match risk-free rates to option expirations (no manual override).
    - **Implied Volatility (IV)**: Dual-mode IV calculation; Yahoo IV during market hours, with a bisection solver and Yahoo IV fallback after hours. Market hours are detected using the `exchange_calendars` library.
    - **P&L Calculation**: Market premiums are used for payoff and metrics, while Black-Scholes is used for Greeks.
    - **Strategy Detection**: Automatic detection and classification of various options strategies including Collar, Partial Collar, Covered Call, Partial Covered Call, Sequential Covered Call, Protective Put, Reverse Collar, and Custom Strategy, based on coverage ratios.
    - **PDF Layout**: A multi-page (6 or 7 pages) PDF template is used, detailing position metrics, P&L scenarios, key dates, probability analysis, Greeks, and data sources. Sequential strategies have specialized templates.
    - **Charting**: Kink-aware chart axis scaling dynamically adjusts based on strategy type to ensure all critical points (strikes, kinks) are visible. Chart height is dynamic and can be overridden.
    - **Metric Calculation**: Min/max P&L metrics are computed using extreme stock prices ($0 to 2x current spot). Collar metrics use exact formulas for ending values.
    - **Constructive Sale**: Warnings are triggered based on specific criteria for long puts.
    - **QCC Warnings**: Based on configurable thresholds.
    - **Sequential Strategies**: Specific logic for detecting, computing, and reporting Sequential Collar Overlays and Sequential Covered Calls. PDF templates are client-focused: Page 1 (position + program summary + layer schedule) → Page 2 (Protection/Call Ladder chart) → Page 3 (Program Evolution table with cumulative premium + Protection/Call-Away Map) → Page 4 (Compact Probability) → Appendix (leg detail, Greeks, yield curve, methodology, warnings). Horizon scenario analysis pages (P&L tables + payoff charts) are removed from sequential PDFs. Mismatched call/put contracts at same expiration are rejected immediately.
    - **Probability Zones**: All zone boundaries use a single reference IV (average of leg IVs) for a coherent lognormal distribution. No per-strike IV mixing. No post-hoc redistribution — CDF partition is exact by construction.
    - **Early Exercise Risk**: Labeled as heuristic estimate using quarterly dividend approximation.
    - **Coverage Metrics**: Include directional exposure fields (`upside_open_shares`, `downside_unprotected_shares`). Legacy `uncovered_shares` fully removed from all user-facing paths.
    - **Import Architecture**: Core compute modules (`pricing.py`, `compute.py`, `sequential_compute.py`) import without yfinance/exchange_calendars/pandas. Market data dependencies are lazy-imported inside function bodies. `compute_options()` accepts optional `curve_data` parameter for offline testing.

## External Dependencies
- **Yahoo Finance**: Primary source for market data, including stock quotes, options chains, and dividend yields.
- **ReportLab**: Used for generating PDF documents.
- **Matplotlib**: Utilized for creating charts embedded within the PDF reports.
- **Recharts**: Powers interactive charts on the frontend.
- **exchange_calendars**: Used for detecting market hours (specifically NYSE/XNYS).
- **Vite**: Frontend build tool.
- **Tailwind CSS v4**: Frontend styling framework.
- **FastAPI**: Python web framework for the backend API.