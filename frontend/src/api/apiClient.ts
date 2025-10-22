const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8001";

export const apiClient = {
  signup: async (email: string, password: string, name: string) => {
    try {
      const res = await fetch(`${API_BASE_URL}/auth/signup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password, name }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Signup failed");
      }

      return res.json();
    } catch (error) {
      // Re-throw network errors as-is so they can be handled appropriately
      if (error instanceof TypeError && error.message.includes('fetch')) {
        throw error;
      }
      // Re-throw other errors
      throw error;
    }
  },
};
