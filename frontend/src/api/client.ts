import axios from 'axios';
import { message } from 'antd';

const client = axios.create({
  baseURL: '/api/v1',
  timeout: 120000,  // 2 分钟超时，避免用户无限等待
});

// Add a request interceptor to include the token in every request
client.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Add a response interceptor to handle errors globally
client.interceptors.response.use(
  (response) => {
    return response;
  },
  (error) => {
    if (error.response) {
      if (error.response.status === 401) {
        // Unauthorized - Token invalid/expired
        // Only reload if we have a token (to avoid infinite loops if public endpoints fail)
        if (localStorage.getItem('token')) {
            console.log("Token expired, clearing storage and reloading...");
            localStorage.removeItem('token');
            localStorage.removeItem('user');
            message.error("登录已过期，请重新登录");
            // Add a slight delay to ensure storage operations complete and user sees the message
            setTimeout(() => {
                window.location.href = '/'; // Force navigation to root which should trigger Login
            }, 1500);
        }
      }
    }
    return Promise.reject(error);
  }
);

export default client;
