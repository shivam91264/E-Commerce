import axios from "axios";

const apiRoot = import.meta.env.VITE_API_URL || (
  import.meta.env.DEV ? "http://127.0.0.1:5000" : ""
);

if (!apiRoot) {
  throw new Error("VITE_API_URL must be configured for the production frontend.");
}

const api = axios.create({
  baseURL: `${apiRoot.replace(/\/+$/, "")}/api`
});

api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem("access_token");
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

export default api;
