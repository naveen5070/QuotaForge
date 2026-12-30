import React, { createContext, useContext, useEffect, useState } from "react";
import { apiFetch, setCsrfToken } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [operatingMode, setOperatingMode] = useState("demo");
  const [isDemoMode, setIsDemoMode] = useState(true);
  const [allowSelfRegistration, setAllowSelfRegistration] = useState(true);
  const [devInboxEnabled, setDevInboxEnabled] = useState(false);
  const [loading, setLoading] = useState(true);
  const [darkMode, setDarkMode] = useState(() => localStorage.getItem("qf_dark") === "true");

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
    localStorage.setItem("qf_dark", String(darkMode));
  }, [darkMode]);

  const refreshMe = async () => {
    try {
      const data = await apiFetch("/api/auth/session");
      setUser(data.authenticated ? data.user : null);
      setCsrfToken(data.csrf_token || "");
      setOperatingMode(data.operating_mode);
      setIsDemoMode(data.is_demo_mode);
      setAllowSelfRegistration(data.allow_self_registration ?? true);
      setDevInboxEnabled(Boolean(data.dev_inbox_enabled));
    } catch {
      setUser(null);
      setCsrfToken("");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshMe();
  }, []);

  const login = async (email, password) => {
    const data = await apiFetch("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setUser(data.user);
    setCsrfToken(data.csrf_token);
    setOperatingMode(data.operating_mode);
    setIsDemoMode(data.is_demo_mode);
    return data.user;
  };

  const demoLogin = async (role) => {
    const data = await apiFetch("/api/auth/demo-login", {
      method: "POST",
      body: JSON.stringify({ role }),
    });
    setUser(data.user);
    setCsrfToken(data.csrf_token);
    setOperatingMode(data.operating_mode);
    setIsDemoMode(data.is_demo_mode);
    return data.user;
  };

  const registerOrganization = async (payload) => {
    const data = await apiFetch("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setUser(data.user);
    setCsrfToken(data.csrf_token);
    setOperatingMode(data.operating_mode);
    setIsDemoMode(data.is_demo_mode);
    return data;
  };

  const logout = async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // Ignore if session already expired
    }
    setUser(null);
    setCsrfToken("");
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        operatingMode,
        isDemoMode,
        allowSelfRegistration,
        devInboxEnabled,
        loading,
        darkMode,
        setDarkMode,
        login,
        demoLogin,
        registerOrganization,
        logout,
        refreshMe,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
