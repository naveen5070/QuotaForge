import React, { createContext, useContext, useEffect, useState } from "react";
import { apiFetch, setCsrfToken } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [operatingMode, setOperatingMode] = useState("unknown");
  const [isDemoMode, setIsDemoMode] = useState(false);
  const [allowSelfRegistration, setAllowSelfRegistration] = useState(true);
  const [devInboxEnabled, setDevInboxEnabled] = useState(false);
  const [backendOffline, setBackendOffline] = useState(false);
  const [loading, setLoading] = useState(true);
  const [darkMode, setDarkMode] = useState(() => localStorage.getItem("qf_dark") === "true");

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
    localStorage.setItem("qf_dark", String(darkMode));
  }, [darkMode]);

  const applyAuthPayload = (data) => {
    setUser(data.user || null);
    setCsrfToken(data.csrf_token || "");
    setOperatingMode(data.operating_mode || "demo");
    setIsDemoMode(Boolean(data.is_demo_mode));
    if (data.allow_self_registration !== undefined) {
      setAllowSelfRegistration(Boolean(data.allow_self_registration));
    }
    if (data.dev_inbox_enabled !== undefined) {
      setDevInboxEnabled(Boolean(data.dev_inbox_enabled));
    }
  };

  const refreshMe = async () => {
    try {
      const data = await apiFetch("/api/auth/session");
      setBackendOffline(false);
      applyAuthPayload({
        ...data,
        user: data.authenticated ? data.user : null,
      });
    } catch (err) {
      if (err.code === "network_error") {
        setBackendOffline(true);
      }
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
    setBackendOffline(false);
    applyAuthPayload(data);
    return data.user;
  };

  const demoLogin = async (role) => {
    const data = await apiFetch("/api/auth/demo-login", {
      method: "POST",
      body: JSON.stringify({ role }),
    });
    setBackendOffline(false);
    applyAuthPayload(data);
    return data.user;
  };

  const registerOrganization = async (payload) => {
    const data = await apiFetch("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setBackendOffline(false);
    applyAuthPayload(data);
    return data;
  };

  const switchOrganization = async (organizationId) => {
    const data = await apiFetch("/api/auth/switch-organization", {
      method: "POST",
      body: JSON.stringify({ organization_id: organizationId }),
    });
    applyAuthPayload(data);
    return data.user;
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
        backendOffline,
        loading,
        darkMode,
        setDarkMode,
        login,
        demoLogin,
        registerOrganization,
        switchOrganization,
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
