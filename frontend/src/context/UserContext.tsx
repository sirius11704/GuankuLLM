import React, { createContext, useState, useContext, useEffect } from 'react';
import type { ReactNode } from 'react';
import { message } from 'antd';
import client from '../api/client';

export const UserRole = {
  ADMIN: 'Administrator',
  PROJECT_MANAGER: 'Project Manager',
  ENGINEER: 'Professional Engineer',
  GUEST: 'Guest'
} as const;

export type UserRole = typeof UserRole[keyof typeof UserRole];

interface User {
  id: number;
  username: string;
  full_name: string;
  role: UserRole;
}

interface UserContextType {
  currentUserRole: UserRole;
  setCurrentUserRole: (role: UserRole) => void;
  user: User | null;
  token: string | null;
  login: (token: string, user: User) => void;
  logout: () => void;
  isAuthenticated: boolean;
}

const UserContext = createContext<UserContextType | undefined>(undefined);

export const UserProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(localStorage.getItem('token'));
  const [currentUserRole, setCurrentUserRole] = useState<UserRole>(UserRole.ENGINEER); // Default for safety

  useEffect(() => {
    // Restore session
    const storedToken = localStorage.getItem('token');
    const storedUser = localStorage.getItem('user');
    if (storedToken && storedUser) {
        setToken(storedToken);
        const parsedUser = JSON.parse(storedUser);
        setUser(parsedUser);
        setCurrentUserRole(parsedUser.role as UserRole);
        // Set bearer token in client
        client.defaults.headers.common['Authorization'] = `Bearer ${storedToken}`;
    }
  }, []);

  const login = (newToken: string, newUser: User) => {
      setToken(newToken);
      setUser(newUser);
      setCurrentUserRole(newUser.role as UserRole);
      localStorage.setItem('token', newToken);
      localStorage.setItem('user', JSON.stringify(newUser));
      client.defaults.headers.common['Authorization'] = `Bearer ${newToken}`;
  };

  const logout = () => {
      setToken(null);
      setUser(null);
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      delete client.defaults.headers.common['Authorization'];
      message.success("Logged out successfully");
  };

  return (
    <UserContext.Provider value={{ 
        currentUserRole, 
        setCurrentUserRole, // Still allow manual override for testing if needed, but primarily driven by user
        user, 
        token, 
        login, 
        logout,
        isAuthenticated: !!token 
    }}>
      {children}
    </UserContext.Provider>
  );
};

export const useUser = () => {
  const context = useContext(UserContext);
  if (context === undefined) {
    throw new Error('useUser must be used within a UserProvider');
  }
  return context;
};
