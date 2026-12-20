import React, { createContext, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';
const AuthContext = createContext(undefined);
export const AuthProvider = ({ children }) => {
    const [user, setUser] = useState(null);
    const [token, setToken] = useState(api.getToken());
    const [isLoading, setIsLoading] = useState(true);
    useEffect(() => {
        async function initAuth() {
            const storedToken = api.getToken();
            if (storedToken) {
                try {
                    const me = await api.getMe();
                    setUser(me);
                    setToken(storedToken);
                }
                catch {
                    // Token invalid or session expired
                    api.clearToken();
                    setUser(null);
                    setToken(null);
                }
            }
            else {
                setUser(null);
                setToken(null);
            }
            setIsLoading(false);
        }
        initAuth();
    }, []);
    const refreshUser = async () => {
        if (!api.getToken()) return;
        try {
            const me = await api.getMe();
            setUser(me);
        }
        catch {
            setUser(null);
        }
    };
    useEffect(() => {
        const handleFocus = () => {
            if (api.getToken()) {
                api.getMe().then((me) => setUser(me)).catch(() => null);
            }
        };
        window.addEventListener('focus', handleFocus);
        return () => window.removeEventListener('focus', handleFocus);
    }, []);
    const login = async (email, pass) => {
        setIsLoading(true);
        try {
            const res = await api.login(email, pass);
            setToken(api.getToken());
            const me = res.user || (await api.getMe());
            setUser(me);
            return me;
        }
        finally {
            setIsLoading(false);
        }
    };
    const register = async (payload) => {
        setIsLoading(true);
        try {
            const res = await api.register(payload);
            setToken(api.getToken());
            const me = res.user || (await api.getMe());
            setUser(me);
            return me;
        }
        finally {
            setIsLoading(false);
        }
    };
    const logout = async () => {
        setIsLoading(true);
        try {
            await api.logout();
        }
        finally {
            setUser(null);
            setToken(null);
            setIsLoading(false);
        }
    };

    // Role & permission checks (purely permission-driven for non-Admin/Owner roles)
    const roleCode = (user?.role_code || user?.role?.role_code || '').toUpperCase();
    const roleName = (user?.role_name || user?.role?.role_name || '').toLowerCase();
    const permissions = Array.isArray(user?.permissions) ? user.permissions : [];
    const isSuperuser = !!user?.is_superuser;
    const isStaff = !!user?.is_staff;
    const isFullAdmin = isSuperuser || isStaff || roleCode === 'ADMIN' || roleCode === 'OWNER' || roleName.includes('admin') || roleName.includes('owner');
    const hasPerm = (code) => {
        if (!user) return false;
        if (isFullAdmin || permissions.includes('*')) return true;
        if (!code) return false;
        return permissions.includes(code);
    };
    const hasAnyPerm = (codes) => {
        if (!Array.isArray(codes) || codes.length === 0) return true;
        return codes.some((c) => hasPerm(c));
    };
    const managementPerms = [
        'employee.view', 'employee.create', 'employee.update', 'employee.delete', 'employee.import', 'employee.export',
        'attendance.view', 'attendance.approve', 'attendance.update',
        'leave.view', 'leave.approve', 'leave.reject',
        'payroll.view', 'payroll.generate', 'payroll.approve',
        'inventory.view', 'inventory.create', 'inventory.update',
        'reports.view', 'reports.export',
        'settings.permissions',
    ];
    const isAdmin = isFullAdmin || permissions.includes('*') || managementPerms.some((p) => permissions.includes(p));
    const isEmployee = !isAdmin;
    const authorityRank = user?.authority_rank ?? (
        isFullAdmin ? 4 : (
            roleCode === 'HR' || hasPerm('payroll.generate') || hasPerm('payroll.approve') ? 3 : (
                roleCode === 'MANAGER' || hasPerm('leave.approve') || hasPerm('employee.view') ? 2 : 1
            )
        )
    );
    return (<AuthContext.Provider value={{
            user,
            token,
            isAuthenticated: !!token && !!user,
            isLoading,
            isAdmin,
            isFullAdmin,
            isEmployee,
            authorityRank,
            permissions,
            hasPerm,
            hasAnyPerm,
            login,
            register,
            logout,
            refreshUser,
        }}>
      {children}
    </AuthContext.Provider>);

};
export const useAuth = () => {
    const context = useContext(AuthContext);
    if (!context) {
        throw new Error('useAuth must be used within an AuthProvider');
    }
    return context;
};
