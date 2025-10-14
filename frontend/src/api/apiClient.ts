export class ApiClient {
  private baseUrl: string;

  constructor() {
    this.baseUrl = import.meta.env.VITE_API_URL;
  }

  private async request(endpoint: string, options: RequestInit) {
    try {
      const response = await fetch(`${this.baseUrl}${endpoint}`, options);

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        const message = errorData.detail || errorData.message || "Something went wrong";
        throw new Error(message);
      }

      if (response.status === 204) return null;

      return await response.json();
    } catch (error: any) {
      throw new Error(error.message || "Network error");
    }
  }

  async login(email: string, password: string): Promise<string> {
    const response = await this.request("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    return response.access_token;
  }

  async signup(email: string, password: string, name: string) {
    return this.request("/auth/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, name }),
    });
  }
}

export const apiClient = new ApiClient();