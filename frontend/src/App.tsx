import {useCallback, useEffect, useMemo, useState} from 'react';
import {HashRouter, Navigate, Route, Routes, useLocation, useNavigate} from 'react-router';
import {AppShell} from '@astryxdesign/core/AppShell';
import {TopNav} from '@astryxdesign/core/TopNav';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Grid} from '@astryxdesign/core/Grid';
import {HStack} from '@astryxdesign/core/HStack';
import {VStack} from '@astryxdesign/core/VStack';
import {Text} from '@astryxdesign/core/Text';
import {Heading} from '@astryxdesign/core/Heading';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Selector} from '@astryxdesign/core/Selector';
import {Table, proportional} from '@astryxdesign/core/Table';
import {Skeleton} from '@astryxdesign/core/Skeleton';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {useToast} from '@astryxdesign/core/Toast';
import type {TableColumn} from '@astryxdesign/core/Table';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts';
import {
  api,
  setCsrfToken,
  type Metrics,
  type Portfolio,
  type Position,
  type Quote,
  type SystemHolding,
  type TapeRow,
  type Trade,
  type User,
} from './api';

const money = new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'});
const number = new Intl.NumberFormat('en-US');
const pct = (value: number | null | undefined) =>
  value === null || value === undefined || !Number.isFinite(value) ? '—' : `${(value * 100).toFixed(2)}%`;
const usd = (value: number | null | undefined) =>
  value === null || value === undefined || !Number.isFinite(value) ? '—' : money.format(value);
const signedUsd = (value: number | null | undefined) =>
  value === null || value === undefined || !Number.isFinite(value)
    ? '—'
    : `${value >= 0 ? '+' : ''}${money.format(value)}`;
const tone = (value: number | null | undefined) => (value ?? 0) >= 0 ? 'bb-positive' : 'bb-negative';
const chartGreen = 'var(--color-data-categorical-green, #247a4d)';
const chartBlue = 'var(--color-data-categorical-blue, #246b9e)';
const chartRed = 'var(--color-data-categorical-red, #a84646)';
const chartNeutral = 'var(--color-text-secondary)';

type Load<T> = {data: T | null; error: string; loading: boolean; reload: () => void};

function useApiData<T>(loader: () => Promise<T>, deps: unknown[] = []): Load<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let active = true;
    loader()
      .then(result => {
        if (!active) return;
        setData(result);
        setError('');
        setLoading(false);
      })
      .catch((err: Error) => {
        if (!active) return;
        setError(err.message);
        setLoading(false);
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, version]);
  return {data, error, loading, reload: () => setVersion(v => v + 1)};
}

function StatusText({loading, error, empty}: {loading: boolean; error: string; empty?: boolean}) {
  if (loading) {
    return (
      <VStack gap={3} width="100%" aria-label="Loading content">
        <Skeleton height={28} width="42%" radius={2} />
        <Skeleton height={120} radius={3} index={1} />
        <Skeleton height={44} radius={2} index={2} />
      </VStack>
    );
  }
  if (error) return <Banner status="error" title={error} />;
  if (empty) return <Text color="secondary">Nothing to show yet.</Text>;
  return null;
}


function Logo() {
  return (
    <VStack gap={0}>
      <Text className="bb-wordmark" weight="bold" size="lg">BigBucks</Text>
      <Text type="supporting" color="secondary">Paper trading desk</Text>
    </VStack>
  );
}

function AuthScreen({onLogin}: {onLogin: (user: User, token: string) => void}) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [username, setUsername] = useState('alice');
  const [password, setPassword] = useState('');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      if (mode === 'register') {
        await api.register({
          username,
          first_name: firstName,
          last_name: lastName,
          email,
          password,
        });
        setMode('login');
        setNotice('Account created. Sign in to start with virtual cash.');
      } else {
        const result = await api.login(username, password);
        onLogin(result.user, result.csrf_token);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <HStack className="bb-auth-wrap">
      <Card className="bb-auth-card" padding={6} elevation="low">
        <VStack gap={4}>
          <VStack gap={1}>
            <Heading level={1}>{mode === 'login' ? 'Log in' : 'Create an account'}</Heading>
            <Text color="secondary">Use your BigBucks username. Demo teaching accounts are documented in the README.</Text>
          </VStack>
          {error && <Banner status="error" title={error} />}
          {notice && <Banner status="success" title={notice} />}
          {mode === 'register' && (
            <>
              <HStack gap={3}>
                <TextInput label="First name" value={firstName} onChange={setFirstName} isRequired width="100%" />
                <TextInput label="Last name" value={lastName} onChange={setLastName} isRequired width="100%" />
              </HStack>
              <TextInput label="Email" type="email" value={email} onChange={setEmail} isRequired autoComplete="email" />
            </>
          )}
          <TextInput label="Username" value={username} onChange={setUsername} isRequired autoComplete="username" autoCapitalize="none" hasAutoCorrect={false} hasSpellCheck={false} onEnter={submit} />
          <TextInput label="Password" type="password" value={password} onChange={setPassword} isRequired autoComplete={mode === 'login' ? 'current-password' : 'new-password'} onEnter={submit} />
          <Button label={mode === 'login' ? 'Log in' : 'Create account'} variant="primary" size="lg" isLoading={busy} onClick={submit} />
          <HStack hAlign="center" gap={2}>
            <Text color="secondary">{mode === 'login' ? 'New here?' : 'Already have an account?'}</Text>
            <Button label={mode === 'login' ? 'Create an account' : 'Log in'} variant="ghost" onClick={() => setMode(mode === 'login' ? 'register' : 'login')} />
          </HStack>
          <Text type="supporting" color="secondary">Paper trading only — never investment advice.</Text>
        </VStack>
      </Card>
    </HStack>
  );
}

function NavBar({user, onLogout}: {user: User; onLogout: () => void}) {
  const navigate = useNavigate();
  const location = useLocation();
  const items = [
    ['Portfolio', '/'],
    ['Trade', '/trade'],
    ['Markets', '/markets'],
    ['Metrics', '/metrics'],
    ['History', '/history'],
    ['Account', '/account'],
  ];
  if (user.role === 'admin') items.push(['Admin', '/admin']);
  return (
    <TopNav
      className="bb-nav"
      heading={<Logo />}
      centerContent={
        <HStack gap={1} wrap="wrap">
          {items.map(([label, path]) => (
            <Button
              key={path}
              label={label}
              variant={location.pathname === path ? 'secondary' : 'ghost'}
              className={location.pathname === path ? 'bb-nav-link bb-nav-active' : 'bb-nav-link'}
              size="sm"
              onClick={() => navigate(path)}
            />
          ))}
        </HStack>
      }
      endContent={
        <HStack gap={2} vAlign="center">
          <Text type="supporting" color="secondary">{user.first_name} {user.last_name}</Text>
          <Button label="Log out" variant="secondary" size="sm" className="bb-logout-button" onClick={onLogout} />
        </HStack>
      }
    />
  );
}

function MetricTile({label, value, detail, numeric}: {label: string; value: string; detail?: string; numeric?: number}) {
  return (
    <Card className="bb-metric-tile" padding={4}>
      <VStack gap={1}>
        <Text type="supporting" color="secondary" className="bb-stat-label">{label}</Text>
        <Text size="2xl" weight="bold" textWrap="nowrap" className={`bb-number ${numeric === undefined ? '' : tone(numeric)}`}>{value}</Text>
        {detail && <Text type="supporting" color="secondary">{detail}</Text>}
      </VStack>
    </Card>
  );
}

function positionColumns(): TableColumn<Position>[] {
  return [
    {key: 'ticker', header: 'Ticker', width: proportional(1, {minWidth: 78}), renderCell: p => <Text weight="semibold">{p.ticker}</Text>},
    {key: 'name', header: 'Name', width: proportional(1, {minWidth: 120}), renderCell: p => <Text color="secondary" textWrap="nowrap">{p.name}</Text>},
    {key: 'quantity', header: 'Shares', align: 'end', width: proportional(1, {minWidth: 72}), renderCell: p => <Text className="bb-number">{number.format(p.quantity)}</Text>},
    {key: 'last', header: 'Last', align: 'end', width: proportional(1, {minWidth: 86}), renderCell: p => <Text className="bb-number">{usd(p.last)}</Text>},
    {key: 'market_value', header: 'Market value', align: 'end', width: proportional(1, {minWidth: 128}), renderCell: p => <Text className="bb-number" weight="semibold">{usd(p.market_value)}</Text>},
    {key: 'avg_cost', header: 'Avg cost', align: 'end', width: proportional(1, {minWidth: 90}), renderCell: p => <Text className="bb-number">{usd(p.avg_cost)}</Text>},
    {key: 'unrealized', header: 'Unrealized', align: 'end', width: proportional(1, {minWidth: 96}), renderCell: p => <Text className={`bb-number ${tone(p.unrealized)}`}>{signedUsd(p.unrealized)}</Text>},
    {key: 'day_pnl', header: 'Day P&L', align: 'end', width: proportional(1, {minWidth: 92}), renderCell: p => <Text className={`bb-number ${tone(p.day_pnl)}`}>{signedUsd(p.day_pnl)}</Text>},
  ];
}

function TradeTicket({onDone, compact = false}: {onDone?: (portfolio: Portfolio) => void; compact?: boolean}) {
  const toast = useToast();
  const tickers = useApiData(api.tickers);
  const [ticker, setTicker] = useState('AAPL');
  const [quantity, setQuantity] = useState('1');
  const [side, setSide] = useState('buy');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const options = tickers.data?.tickers.length ? tickers.data.tickers : ['AAPL', 'MSFT', 'NVDA', 'SPY'];

  async function submit() {
    setBusy(true);
    setError('');
    try {
      const result = await api.trade(ticker, quantity, side);
      const message = `${side === 'buy' ? 'Bought' : 'Sold'} ${quantity} ${ticker}.`;
      toast({body: message, uniqueID: 'trade'});
      onDone?.(result.portfolio);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card elevation="low" padding={compact ? 4 : 5}>
      <VStack gap={compact ? 3 : 4}>
        <VStack gap={1}>
          <Heading level={compact ? 4 : 3}>Order details</Heading>
          <Text color="secondary">{compact ? 'Paper fills at the last close.' : 'Whole shares at the last stored close. No commissions or real money.'}</Text>
        </VStack>
        {error && <Banner status="error" title={error} />}
        {compact ? (
          <Grid columns={{minWidth: 120}} gap={2}>
            <Selector label="Ticker" options={options} value={ticker} onChange={value => setTicker(value || 'AAPL')} hasSearch />
            <TextInput label="Shares" value={quantity} onChange={setQuantity} inputMode="numeric" isRequired />
          </Grid>
        ) : (
          <>
            <Selector label="Ticker" options={options} value={ticker} onChange={value => setTicker(value || 'AAPL')} hasSearch />
            <TextInput label="Shares" value={quantity} onChange={setQuantity} inputMode="numeric" isRequired />
          </>
        )}
        <Selector label="Side" options={[{value: 'buy', label: 'Buy'}, {value: 'sell', label: 'Sell'}]} value={side} onChange={value => setSide(value || 'buy')} />
        <Button label="Place order" variant="primary" size="lg" isLoading={busy} onClick={submit} />
      </VStack>
    </Card>
  );
}

function Dashboard({user}: {user: User}) {
  const navigate = useNavigate();
  const portfolio = useApiData(api.portfolio);
  const data = portfolio.data;
  const positions = data?.positions || [];
  const columns = useMemo(() => positionColumns(), []);
  const asOf = positions.find(p => p.as_of)?.as_of;

  return (
    <VStack className="bb-page" padding={5} gap={5}>
      <StatusText loading={portfolio.loading} error={portfolio.error} />
      {data && (
        <>
          <HStack className="bb-page-head" hAlign="between" wrap="wrap" gap={4}>
            <VStack gap={1}>
              <Text className="bb-eyebrow">Portfolio</Text>
              <Heading level={1}>Hello, {user.first_name}</Heading>
              <Text color="secondary">Mark to market on last close{asOf ? ` · as of ${asOf}` : ''}.</Text>
            </VStack>
            <Button label="Place an order" variant="primary" onClick={() => navigate('/trade')} />
          </HStack>
          <Grid className="bb-stat-grid" columns={{minWidth: 170}} gap={3}>
            <MetricTile label="Equity" value={usd(data.equity)} />
            <MetricTile label="Cash" value={usd(data.cash)} />
            <MetricTile label="Holdings" value={usd(data.invested)} />
            <MetricTile label="Total P&L" value={signedUsd(data.total_pnl)} detail={`${pct(data.total_pnl_pct)} vs ${usd(data.starting_cash)} start`} numeric={data.total_pnl} />
          </Grid>
          <Card className="bb-positions" padding={5}>
            <VStack gap={4}>
              <HStack hAlign="between" wrap="wrap" gap={2}>
                <Heading level={2}>Holdings</Heading>
                {positions.length > 0 && <Text color="secondary">Day P&L <Text className={`bb-number ${tone(data.day_pnl)}`}>{signedUsd(data.day_pnl)}</Text></Text>}
              </HStack>
              <Table data={positions} columns={columns} idKey={p => p.ticker} density="compact" dividers="rows" hasHover textOverflow="truncate" emptyState={<EmptyState title="No holdings yet" description="Search a ticker, then buy whole shares at last close." isCompact />} />
            </VStack>
          </Card>
        </>
      )}
    </VStack>
  );
}

function TradePage() {
  const portfolio = useApiData(api.portfolio);
  return (
    <VStack className="bb-page" padding={5} gap={5}>
      <VStack className="bb-page-head" gap={1}>
        <Text className="bb-eyebrow">Trade</Text>
        <Heading level={1}>Place an order</Heading>
        <Text color="secondary">Whole shares at last close. Cash available {usd(portfolio.data?.cash)}.</Text>
      </VStack>
      <HStack className="bb-grid-two bb-trade-layout">
        <VStack className="bb-trade-ticket-slot"><TradeTicket onDone={portfolio.reload} /></VStack>
        <Card className="bb-muted-card" padding={5}>
          <VStack gap={3}>
            <Heading level={2}>How fills work</Heading>
            <Text color="secondary">Orders fill at the last adjusted close in the stored price history. Buys debit cash; sells credit it. A fill is all-or-nothing — if cash or shares are short, nothing posts.</Text>
            <Text color="secondary">There are no commissions, slippage, or after-hours prints. That is intentional for this course simulator.</Text>
          </VStack>
        </Card>
      </HStack>
    </VStack>
  );
}

function QuoteHeader({quote}: {quote: Quote}) {
  return (
    <HStack hAlign="between" wrap="wrap" gap={4}>
      <VStack gap={1}>
        <HStack gap={2} vAlign="center"><Text className="bb-ticker-pill">{quote.ticker}</Text><Heading level={2}>{quote.name}</Heading></HStack>
        <Text color="secondary">{quote.overview.Exchange || '—'} · {quote.overview.Sector || '—'} · as of {quote.as_of}</Text>
      </VStack>
      <VStack gap={0} hAlign="end">
        <Text type="display-2" weight="bold" className="bb-number">{usd(quote.last)}</Text>
        <Text className={`bb-number ${tone(quote.change)}`} weight="semibold">{signedUsd(quote.change)} ({pct(quote.change_pct)})</Text>
      </VStack>
    </HStack>
  );
}

function Markets() {
  const [symbol, setSymbol] = useState('AAPL');
  const [selected, setSelected] = useState('AAPL');
  const quote = useApiData(() => api.quote(selected), [selected]);
  const series = useApiData(() => api.series(selected), [selected]);
  const compare = useApiData(() => api.compare(selected), [selected]);
  const chartData = useMemo(() => {
    if (!series.data) return [];
    const sdata = series.data; return sdata.dates.map((date, index) => ({date, price: sdata.adj_close[index], cumulative: sdata.cumulative[index]}));
  }, [series.data]);
  const compareData = useMemo(() => {
    if (!compare.data) return [];
    const cdata = compare.data; return cdata.dates.map((date, index) => ({date, asset: cdata.a_cum[index], spy: cdata.b_cum[index]}));
  }, [compare.data]);

  return (
    <VStack className="bb-page" padding={5} gap={5}>
      <HStack hAlign="between" wrap="wrap" gap={3}>
        <VStack gap={1}><Heading level={1}>Markets</Heading><Text color="secondary">Explore delayed teaching prices and compare against SPY.</Text></VStack>
        <HStack className="bb-market-search" gap={2}>
          <TextInput label="Ticker" isLabelHidden value={symbol} onChange={value => setSymbol(value.toUpperCase())} placeholder="AAPL" onEnter={() => setSelected(symbol)} containerClassName="bb-market-search-input" />
          <Button label="View" variant="primary" onClick={() => setSelected(symbol)} />
        </HStack>
      </HStack>
      {quote.error ? <Banner status="error" title={quote.error} /> : quote.data && (
        <HStack className="bb-grid-markets">
          <VStack gap={5}>
            <Card padding={5} elevation="low"><QuoteHeader quote={quote.data} /></Card>
            <Card padding={5}>
              <VStack gap={3}>
                <Heading level={3}>Price history</Heading>
                <HStack className="bb-chart">
                  <ResponsiveContainer width="100%" height={290}>
                    <AreaChart data={chartData} margin={{left: 0, right: 8, top: 8, bottom: 0}}>
                      <defs><linearGradient id="priceFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor={chartGreen} stopOpacity={0.28}/><stop offset="100%" stopColor={chartGreen} stopOpacity={0.02}/></linearGradient></defs>
                      <CartesianGrid stroke="var(--color-border)" vertical={false} />
                      <XAxis dataKey="date" minTickGap={48} tick={{fill: chartNeutral, fontSize: 12}} axisLine={false} tickLine={false} />
                      <YAxis domain={['auto', 'auto']} tick={{fill: chartNeutral, fontSize: 12}} axisLine={false} tickLine={false} width={72} tickFormatter={v => `$${Number(v).toFixed(0)}`} />
                      <Tooltip formatter={(v) => [usd(Number(v)), 'Adjusted close']} labelFormatter={l => `Date: ${l}`} />
                      <Area type="monotone" dataKey="price" stroke={chartGreen} strokeWidth={2.5} fill="url(#priceFill)" dot={false} />
                    </AreaChart>
                  </ResponsiveContainer>
                </HStack>
              </VStack>
            </Card>
            <Card padding={5}>
              <VStack gap={3}>
                <HStack hAlign="between"><VStack gap={0}><Heading level={3}>Versus SPY</Heading><Text color="secondary">Cumulative return from the first aligned observation</Text></VStack><Badge label={compare.data?.ticker || selected} /></HStack>
                <HStack className="bb-chart-sm">
                  <ResponsiveContainer width="100%" height={220}>
                    <LineChart data={compareData}>
                      <CartesianGrid stroke="var(--color-border)" vertical={false} />
                      <XAxis dataKey="date" hide />
                      <YAxis tickFormatter={v => `${(Number(v) * 100).toFixed(0)}%`} tick={{fill: chartNeutral, fontSize: 12}} axisLine={false} tickLine={false} width={54} />
                      <Tooltip formatter={(v, name) => [pct(Number(v)), name === 'asset' ? compare.data?.ticker : 'SPY']} />
                      <Line type="monotone" dataKey="asset" stroke={chartGreen} strokeWidth={2.5} dot={false} />
                      <Line type="monotone" dataKey="spy" stroke={chartBlue} strokeWidth={2} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </HStack>
              </VStack>
            </Card>
          </VStack>
          <VStack gap={4}>
            <Card padding={4}>
              <VStack gap={3}>
                <Heading level={4}>Market snapshot</Heading>
                <VStack gap={2}>
                  <HStack hAlign="between"><Text color="secondary">Open</Text><Text weight="semibold" className="bb-number">{usd(quote.data.open)}</Text></HStack>
                  <HStack hAlign="between"><Text color="secondary">Day range</Text><Text weight="semibold" className="bb-number">{usd(quote.data.low)} – {usd(quote.data.high)}</Text></HStack>
                  <HStack hAlign="between"><Text color="secondary">Volume</Text><Text weight="semibold" className="bb-number">{number.format(quote.data.volume)}</Text></HStack>
                </VStack>
              </VStack>
            </Card>
            <TradeTicket compact />
          </VStack>
        </HStack>
      )}
    </VStack>
  );
}

function FrontierChart({data}: {data: Metrics}) {
  const frontier = (data.returns_volatilities || []).map(([risk, ret]) => ({risk: risk * 100, return: ret * 100}));
  const gmv = data.gmv_point ? [{risk: data.gmv_point[0] * 100, return: data.gmv_point[1] * 100}] : [];
  return (
    <HStack className="bb-chart">
      <ResponsiveContainer width="100%" height={300}>
        <ScatterChart margin={{left: 8, right: 12, top: 10, bottom: 0}}>
          <CartesianGrid stroke="var(--color-border)" />
          <XAxis type="number" dataKey="risk" name="Volatility" unit="%" tick={{fill: chartNeutral, fontSize: 12}} />
          <YAxis type="number" dataKey="return" name="Return" unit="%" tick={{fill: chartNeutral, fontSize: 12}} />
          <ZAxis type="number" range={[70, 70]} />
          <Tooltip cursor={{strokeDasharray: '3 3'}} formatter={(v, name) => [`${Number(v).toFixed(2)}%`, name]} />
          <Scatter name="Frontier" data={frontier} fill={chartGreen} line shape="circle" />
          <Scatter name="Global minimum variance" data={gmv} fill={chartRed} shape="diamond" />
        </ScatterChart>
      </ResponsiveContainer>
    </HStack>
  );
}

function MetricsPage() {
  const metrics = useApiData(api.metrics);
  const data = metrics.data;
  return (
    <VStack className="bb-page" padding={5} gap={5}>
      <VStack gap={1}><Heading level={1}>Portfolio intelligence</Heading><Text color="secondary">Risk, diversification, and efficient-frontier analytics computed from overlapping daily returns.</Text></VStack>
      <StatusText loading={metrics.loading} error={metrics.error} />
      {data && (
        <>
          <HStack className="bb-metric-grid">
            <MetricTile label="Sharpe ratio" value={data.sharpe_ratio === null ? '—' : data.sharpe_ratio.toFixed(2)} detail={`${data.n_obs} daily observations`} numeric={data.sharpe_ratio ?? undefined} />
            <MetricTile label="Expected return" value={pct(data.portfolio_return)} detail="Annualized historical mean" numeric={data.portfolio_return ?? undefined} />
            <MetricTile label="Volatility" value={pct(data.portfolio_volatility)} detail="Annualized holdings volatility" numeric={data.portfolio_volatility ? -data.portfolio_volatility : undefined} />
            <MetricTile label="Back-cast return" value={pct(data.holding_period_return)} detail={`${data.window_start} → ${data.window_end}`} numeric={data.holding_period_return ?? undefined} />
          </HStack>
          <HStack className="bb-grid-two">
            <Card padding={5}>
              <VStack gap={3}>
                <HStack hAlign="between"><VStack gap={0}><Heading level={3}>Mean-variance frontier</Heading><Text color="secondary">Unconstrained teaching frontier; short sales allowed</Text></VStack><Badge label="Markowitz" variant="green" /></HStack>
                <FrontierChart data={data} />
              </VStack>
            </Card>
            <VStack gap={4}>
              <Card padding={4}>
                <VStack gap={3}>
                  <Heading level={4}>Current weights</Heading>
                  {data.tickers.map((ticker, i) => (
                    <HStack key={ticker} hAlign="between"><HStack gap={2}><Text className="bb-ticker-pill">{ticker}</Text></HStack><Text className="bb-number" weight="semibold">{pct(data.weight_vector[i])}</Text></HStack>
                  ))}
                </VStack>
              </Card>
              <Card padding={4}>
                <VStack gap={3}>
                  <Heading level={4}>Correlation</Heading>
                  {data.tickers.map((rowTicker, i) => (
                    <VStack key={rowTicker} gap={1}>
                      <Text type="supporting" color="secondary">{rowTicker}</Text>
                      <HStack gap={2} wrap="wrap">{data.correlation_matrix[i].map((value, j) => <Badge key={data.tickers[j]} label={`${data.tickers[j]} ${value.toFixed(2)}`} variant={value > 0.5 ? 'green' : value < 0 ? 'red' : 'neutral'} />)}</HStack>
                    </VStack>
                  ))}
                </VStack>
              </Card>
            </VStack>
          </HStack>
          <Card padding={4}><Text color="secondary">{data.notes}</Text></Card>
        </>
      )}
    </VStack>
  );
}

function HistoryPage() {
  const [page, setPage] = useState(1);
  const history = useApiData(() => api.history(page), [page]);
  const columns: TableColumn<Trade>[] = [
    {key: 'created_at', header: 'Time', renderCell: t => <Text color="secondary">{t.created_at}</Text>},
    {key: 'ticker', header: 'Asset', width: proportional(2, {minWidth: 220}), renderCell: t => <Text className="bb-ticker-pill">{t.ticker}</Text>},
    {key: 'side', header: 'Side', renderCell: t => <Badge label={t.side.toUpperCase()} variant={t.side === 'buy' ? 'green' : 'orange'} />},
    {key: 'quantity', header: 'Shares', align: 'end', renderCell: t => <Text className="bb-number">{number.format(t.quantity)}</Text>},
    {key: 'unit_price', header: 'Price', align: 'end', renderCell: t => <Text className="bb-number">{usd(t.unit_price)}</Text>},
    {key: 'total_price', header: 'Total', align: 'end', renderCell: t => <Text className="bb-number" weight="semibold">{usd(t.total_price)}</Text>},
  ];
  return (
    <VStack className="bb-page" padding={5} gap={5}>
      <HStack hAlign="between"><VStack gap={1}><Heading level={1}>Journal</Heading><Text color="secondary">Append-only record of every paper trade.</Text></VStack><HStack gap={2}><Button label="Newer" isDisabled={!history.data?.has_previous} onClick={() => setPage(p => Math.max(1, p - 1))} /><Button label="Older" isDisabled={!history.data?.has_next} onClick={() => setPage(p => p + 1)} /></HStack></HStack>
      <Card padding={5}><StatusText loading={history.loading} error={history.error} />{history.data && (history.data.trades.length ? <Table data={history.data.trades} columns={columns} idKey="id" hasHover /> : <EmptyState title="No trades yet" description="Your paper-trading journal will appear here after the first order." />)}</Card>
    </VStack>
  );
}

function AccountPage({user}: {user: User}) {
  const toast = useToast();
  const [email, setEmail] = useState(user.email);
  const [emailPassword, setEmailPassword] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  async function submit(intent: 'email' | 'password') {
    setMessage('');
    setError('');
    try {
      await api.account(intent === 'email'
        ? {intent, email, current_password: emailPassword}
        : {intent, current_password: currentPassword, password: newPassword, password_confirm: confirmPassword});
      const text = intent === 'email' ? 'Email updated.' : 'Password updated. Other sessions were signed out.';
      setMessage(text);
      toast({body: text, uniqueID: 'account'});
    } catch (err) { setError((err as Error).message); }
  }
  return (
    <VStack className="bb-page" padding={5} gap={5}>
      <VStack gap={1}><Heading level={1}>Account security</Heading><Text color="secondary">Sensitive changes require your current password.</Text></VStack>
      {message && <Banner status="success" title={message} />}
      {error && <Banner status="error" title={error} />}
      <HStack className="bb-grid-account">
        <Card padding={5}><VStack gap={4}><VStack gap={1}><Heading level={3}>Profile</Heading><Text color="secondary">The email instructors use to identify this account.</Text></VStack><TextInput label="Email" type="email" value={email} onChange={setEmail} /><TextInput label="Current password" type="password" value={emailPassword} onChange={setEmailPassword} /><HStack hAlign="end"><Button label="Update email" variant="primary" onClick={() => submit('email')} /></HStack></VStack></Card>
        <Card padding={5}><VStack gap={4}><VStack gap={1}><Heading level={3}>Password</Heading><Text color="secondary">Use a unique passphrase; other sessions are revoked.</Text></VStack><TextInput label="Current password" type="password" value={currentPassword} onChange={setCurrentPassword} /><TextInput label="New password" type="password" value={newPassword} onChange={setNewPassword} /><TextInput label="Confirm new password" type="password" value={confirmPassword} onChange={setConfirmPassword} /><HStack hAlign="end"><Button label="Change password" variant="primary" onClick={() => submit('password')} /></HStack></VStack></Card>
      </HStack>
    </VStack>
  );
}

function AdminPage() {
  const summary = useApiData(api.adminSummary);
  const holdings = useApiData(api.adminHoldings);
  const analysis = useApiData(api.adminAnalysis);
  const [subject, setSubject] = useState('');
  const userMetrics = useApiData(
    () => subject ? api.adminUserMetrics(Number(subject)) : Promise.resolve(null),
    [subject],
  );
  const userColumns: TableColumn<User>[] = [
    {key: 'username', header: 'User', width: proportional(2), renderCell: u => <VStack gap={0}><Text weight="semibold">{u.username}</Text><Text type="supporting" color="secondary">{u.first_name} {u.last_name}</Text></VStack>},
    {key: 'email', header: 'Email', width: proportional(2)},
    {key: 'role', header: 'Role', width: proportional(1), renderCell: u => <Badge label={u.role} variant={u.role === 'admin' ? 'purple' : 'neutral'} />},
  ];
  const tapeColumns: TableColumn<TapeRow>[] = [
    {key: 'ticker', header: 'Ticker', renderCell: r => <Text className="bb-ticker-pill">{r.ticker}</Text>},
    {key: 'name', header: 'Name'},
    {key: 'shares_bought', header: 'Bought', align: 'end', renderCell: r => <Text className="bb-number bb-positive">{number.format(r.shares_bought)}</Text>},
    {key: 'shares_sold', header: 'Sold', align: 'end', renderCell: r => <Text className="bb-number bb-negative">{number.format(r.shares_sold)}</Text>},
  ];
  const holdingColumns: TableColumn<SystemHolding>[] = [
    {key: 'ticker', header: 'Ticker', renderCell: r => <Text className="bb-ticker-pill">{r.ticker}</Text>},
    {key: 'name', header: 'Name'},
    {key: 'shares', header: 'Shares', align: 'end', renderCell: r => <Text className="bb-number">{number.format(r.shares)}</Text>},
    {key: 'last', header: 'Last', align: 'end', renderCell: r => <Text className="bb-number">{usd(r.last)}</Text>},
    {key: 'market_value', header: 'Value', align: 'end', renderCell: r => <Text className="bb-number" weight="semibold">{usd(r.market_value)}</Text>},
  ];
  const users = summary.data?.users || [];
  return (
    <VStack className="bb-page" padding={5} gap={5}>
      <VStack gap={1}><Heading level={1}>Classroom console</Heading><Text color="secondary">System activity, aggregate exposure, and student portfolio diagnostics.</Text></VStack>
      <StatusText loading={summary.loading} error={summary.error} />
      {summary.data && (
        <HStack className="bb-grid-equal">
          <Card padding={5}><VStack gap={4}><HStack hAlign="between"><VStack gap={0}><Heading level={3}>Users</Heading><Text color="secondary">Select a student below for metrics</Text></VStack><Text type="supporting" color="secondary">{users.length} accounts</Text></HStack><Table data={users} columns={userColumns} idKey="id" hasHover textOverflow="truncate" /></VStack></Card>
          <VStack gap={4}>
            <Card padding={4}><VStack gap={3}><HStack hAlign="between"><Heading level={4}>Today’s tape</Heading><Badge label={summary.data.date} /></HStack><Table data={summary.data.tape} columns={tapeColumns} idKey="ticker" density="compact" emptyState={<Text color="secondary">No trades today.</Text>} /></VStack></Card>
            <Card padding={4}><VStack gap={3}><Heading level={4}>Student metrics</Heading><Selector label="Student" options={users.map(u => ({value: String(u.id), label: u.username}))} value={subject || null} onChange={value => setSubject(value || '')} hasClear /><StatusText loading={subject !== '' && userMetrics.loading} error={userMetrics.error} empty={!subject} />{userMetrics.data && <HStack className="bb-metric-grid"><MetricTile label="Sharpe" value={userMetrics.data.sharpe_ratio?.toFixed(2) || '—'} numeric={userMetrics.data.sharpe_ratio ?? undefined} /><MetricTile label="Return" value={pct(userMetrics.data.portfolio_return)} numeric={userMetrics.data.portfolio_return ?? undefined} /><MetricTile label="Volatility" value={pct(userMetrics.data.portfolio_volatility)} /></HStack>}</VStack></Card>
          </VStack>
        </HStack>
      )}
      <HStack className="bb-grid-equal">
        <Card padding={5}><VStack gap={4}><HStack hAlign="between"><VStack gap={0}><Heading level={3}>Aggregate holdings</Heading><Text color="secondary">Shares summed across all student accounts</Text></VStack>{holdings.data && <Text type="supporting" color="secondary">{holdings.data.holdings.length} tickers</Text>}</HStack><StatusText loading={holdings.loading} error={holdings.error} />{holdings.data && <Table data={holdings.data.holdings} columns={holdingColumns} idKey="ticker" hasHover emptyState={<Text color="secondary">No system holdings.</Text>} />}</VStack></Card>
        <Card padding={5}><VStack gap={4}><HStack hAlign="between"><VStack gap={0}><Heading level={3}>System frontier</Heading><Text color="secondary">Equal-weighted across unique held tickers</Text></VStack><Badge label="Teaching view" variant="green" /></HStack><StatusText loading={analysis.loading} error={analysis.error} />{analysis.data && <><FrontierChart data={analysis.data} /><Text type="supporting" color="secondary">{analysis.data.notes}</Text></>}</VStack></Card>
      </HStack>
    </VStack>
  );
}

function Shell({user, onLogout}: {user: User; onLogout: () => void}) {
  return (
    <AppShell height="auto" variant="surface" contentPadding={0} topNav={<NavBar user={user} onLogout={onLogout} />}>
      <Routes>
        <Route path="/" element={<Dashboard user={user} />} />
        <Route path="/trade" element={<TradePage />} />
        <Route path="/markets" element={<Markets />} />
        <Route path="/metrics" element={<MetricsPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/account" element={<AccountPage user={user} />} />
        <Route path="/admin" element={user.role === 'admin' ? <AdminPage /> : <Navigate to="/" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    api.me()
      .then(result => {
        setCsrfToken(result.csrf_token);
        setUser(result.user);
      })
      .catch(() => setUser(null))
      .finally(() => setReady(true));
  }, []);
  const logout = useCallback(() => {
    void api.logout().finally(() => setUser(null));
  }, []);
  if (!ready) {
    return <HStack className="bb-auth-wrap"><Text color="secondary">Loading BigBucks…</Text></HStack>;
  }
  if (!user) {
    return <AuthScreen onLogin={(nextUser, token) => { setCsrfToken(token); setUser(nextUser); }} />;
  }
  return (
    <HashRouter>
      <Shell user={user} onLogout={logout} />
    </HashRouter>
  );
}
