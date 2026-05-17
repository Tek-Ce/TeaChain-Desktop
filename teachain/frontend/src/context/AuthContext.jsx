import React, { createContext, useContext, useReducer, useEffect } from 'react';
import { api, getToken, setToken, clearToken } from '../api';

const AuthContext = createContext(null);

const initialState = {
  farmer: null,
  token: getToken(),
  isAuthenticated: !!getToken(),
};

function reducer(state, action) {
  switch (action.type) {
    case 'LOGIN':
      return { farmer: action.farmer, token: action.token, isAuthenticated: true };
    case 'LOGOUT':
      return { farmer: null, token: null, isAuthenticated: false };
    case 'SET_FARMER':
      return { ...state, farmer: action.farmer };
    default:
      return state;
  }
}

export function AuthProvider({ children }) {
  const [state, dispatch] = useReducer(reducer, initialState);

  useEffect(() => {
    if (state.token && !state.farmer) {
      api.get('/api/v1/auth/me').then((r) => {
        if (r?.status === 'success') {
          dispatch({ type: 'SET_FARMER', farmer: r.data });
        }
      });
    }
  }, [state.token]);

  const login = (token, farmer) => {
    setToken(token);
    dispatch({ type: 'LOGIN', token, farmer });
  };

  const logout = () => {
    clearToken();
    dispatch({ type: 'LOGOUT' });
  };

  return (
    <AuthContext.Provider value={{ ...state, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
