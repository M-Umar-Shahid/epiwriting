const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8001";

export const apiClient = {
  async signup(email: string, password: string, name: string) {
    const response = await fetch(`${API_BASE_URL}/auth/signup`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, name }),
    });
    const data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || "Signup failed");
    return data;
  },

  async login(email: string, password: string) {
    const response = await fetch(`${API_BASE_URL}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }), // ✅ FastAPI expects email, not username
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Invalid credentials");
    return data;
  },
};
