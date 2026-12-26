import { createContext, useContext, useState, useEffect } from 'react';
import api from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser]               = useState(null);
  const [loading, setLoading]         = useState(true);
  const [locationId, setLocationId]   = useState(null);
  const [hasApiKey, setHasApiKey]     = useState(false);
  const [role, setRole]               = useState(null);
  const [plan, setPlan]               = useState(null);
  const [trialDaysLeft, setTrialDaysLeft] = useState(null);
  const [syncVersion, setSyncVersion] = useState(0);

  const extractLocation = (userData) => {
    const loc = userData?.locations?.[0];
    if (loc) {
      setLocationId(loc.id);
      setHasApiKey(!!loc.has_api_key);
      setRole(loc.access_role || null);
      setPlan(loc.plan || null);
      setTrialDaysLeft(loc.trial_days_left ?? null);
    } else {
      setLocationId(null);
      setHasApiKey(false);
      setRole(null);
      setPlan(null);
      setTrialDaysLeft(null);
    }
  };

  // On mount, validate stored token
  useEffect(() => {
    const token = localStorage.getItem('ts_token');
    // eslint-disable-next-line react-hooks/set-state-in-effect -- intentional
    if (!token) { setLoading(false); return; }
    api.defaults.headers.common['Authorization'] = `Bearer ${token}`;
    api.get('/auth/me')
      .then(res => {
        setUser(res.data);
        extractLocation(res.data);
      })
      .catch(() => {
        localStorage.removeItem('ts_token');
        delete api.defaults.headers.common['Authorization'];
      })
      .finally(() => setLoading(false));
  }, []);

  // Re-fetch all page data when the user switches back to this tab
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === 'visible') {
        setSyncVersion(v => v + 1);
      }
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, []);

  const loginAsDemo = async () => {
    const res = await api.post('/auth/demo', null, { timeout: 90000 });
    localStorage.setItem('ts_token', res.data.token);
    api.defaults.headers.common['Authorization'] = `Bearer ${res.data.token}`;
    setUser(res.data.user);
    extractLocation(res.data.user);
    return res.data.user;
  };

  const refreshLocation = async () => {
    try {
      const res = await api.get('/auth/me');
      setUser(res.data);
      extractLocation(res.data);
    } catch { /* ignore */ }
  };

  const isOwnerOrAdmin = role === 'owner' || role === 'admin';
  const isDemo = locationId === 3;

  return (
    <AuthContext.Provider value={{
      user, loading, loginAsDemo,
      locationId, hasApiKey, refreshLocation,
      role, isOwnerOrAdmin, isDemo,
      plan, trialDaysLeft,
      syncVersion,
    }}>
      {children}
    </AuthContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components -- intentional
export const useAuth = () => useContext(AuthContext);
