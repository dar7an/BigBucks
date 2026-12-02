import {createContext, useCallback, useContext, type ReactNode} from 'react';
import {api, type Portfolio} from './api';
import {useApiData, type ApiData} from './lib/use-api-data';

const PortfolioContext = createContext<ApiData<Portfolio> | null>(null);

export function PortfolioProvider({children}: {children: ReactNode}) {
  const loader = useCallback(() => api.portfolio(), []);
  const value = useApiData(loader);
  return <PortfolioContext.Provider value={value}>{children}</PortfolioContext.Provider>;
}

export function usePortfolio() {
  const value = useContext(PortfolioContext);
  if (!value) throw new Error('usePortfolio must be used inside PortfolioProvider');
  return value;
}
