const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8001";

export const apiClient = {
  signup: async (email: string, password: string, name: string) => {
    const res = await fetch(`${API_BASE_URL}/api/v1/auth/signup`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email,
        name,
        password,
        identifier: email 
      }),
    });
    

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Signup failed");
    }

    return res.json();
  },
};
