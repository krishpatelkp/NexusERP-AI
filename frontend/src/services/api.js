/**
 * NexusERP-AI Frontend API Service
 * Connects React UI to Django REST Framework backend on http://127.0.0.1:8000/api/
 */
const API_BASE = import.meta.env.VITE_API_URL || '/api';

function extractApiError(errData, statusCode) {
    if (Array.isArray(errData)) {
        const joined = errData.map((x) => (typeof x === 'string' ? x : JSON.stringify(x))).join(' ');
        if (joined) return joined;
    }
    if (errData && typeof errData === 'object') {
        if (errData.detail) return errData.detail;
        if (errData.error) return errData.error;
        if (errData.message) return errData.message;
        const fieldMsgs = Object.entries(errData)
            .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(' ') : v}`)
            .join(' | ');
        if (fieldMsgs) return fieldMsgs;
    }
    return `HTTP ${statusCode}`;
}

export function getLocalDateString(date = new Date()) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
}

export function formatTimeDisplay(value) {
    if (!value) return '—';
    const str = String(value);
    if (str.includes('T') || /^\d{4}-\d{2}-\d{2}/.test(str)) {
        const dt = new Date(str);
        if (!Number.isNaN(dt.getTime())) {
            return dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
        }
    }
    return str;
}

class APIService {
    token = localStorage.getItem('nexuserp_token');
    refreshPromise = null;
    setToken(token) {
        this.token = token;
        localStorage.setItem('nexuserp_token', token);
    }
    getToken() {
        return this.token || localStorage.getItem('nexuserp_token');
    }
    clearToken() {
        this.token = null;
        localStorage.removeItem('nexuserp_token');
    }
    async ensureAuth() {
        if (!this.token) {
            this.token = localStorage.getItem('nexuserp_token');
        }
    }
    async refreshAccessToken() {
        if (this.refreshPromise) {
            return this.refreshPromise;
        }
        const refreshToken = localStorage.getItem('nexuserp_refresh_token');
        if (!refreshToken) {
            return null;
        }
        this.refreshPromise = (async () => {
            try {
                const res = await fetch(`${API_BASE}/auth/token/refresh/`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ refresh: refreshToken }),
                });
                if (!res.ok) {
                    return null;
                }
                const data = await res.json().catch(() => ({}));
                if (data.access) {
                    this.setToken(data.access);
                    if (data.refresh) {
                        localStorage.setItem('nexuserp_refresh_token', data.refresh);
                    }
                    return data.access;
                }
                return null;
            }
            catch {
                return null;
            }
            finally {
                this.refreshPromise = null;
            }
        })();
        return this.refreshPromise;
    }
    async request(endpoint, options = {}) {
        const { _retried = false, ...fetchOptions } = options;
        await this.ensureAuth();
        const headers = {
            'Content-Type': 'application/json',
            ...fetchOptions.headers,
        };
        if (this.token) {
            headers['Authorization'] = `Bearer ${this.token}`;
        }
        let response = await fetch(`${API_BASE}${endpoint}`, {
            ...fetchOptions,
            headers,
        });
        if (response.status === 401 && !_retried) {
            const newToken = await this.refreshAccessToken();
            if (newToken) {
                return this.request(endpoint, { ...options, _retried: true });
            }
        }
        if (response.status === 401) {
            this.clearToken();
            localStorage.removeItem('nexuserp_refresh_token');
            const errData = await response.json().catch(() => ({}));
            throw new Error(errData.detail || errData.error || errData.message || 'Session expired. Please sign in again.');
        }
        if (!response.ok) {
            const errData = await response.json().catch(() => ({}));
            throw new Error(extractApiError(errData, response.status));
        }
        if (response.status === 204) {
            return { message: 'Success' };
        }
        return response.json();
    }

    /**
     * Login with user credentials
     */
    async login(email, password) {
        const res = await fetch(`${API_BASE}/auth/login/`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password }),
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.error || data.detail || 'Login failed');
        }
        const token = data.tokens?.access || data.access;
        const refresh = data.tokens?.refresh || data.refresh;
        if (token)
            this.setToken(token);
        if (refresh)
            localStorage.setItem('nexuserp_refresh_token', refresh);
        return data;
    }
    /**
     * Logout user
     */
    async logout() {
        try {
            const refreshToken = localStorage.getItem('nexuserp_refresh_token');
            await fetch(`${API_BASE}/auth/logout/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    Authorization: `Bearer ${this.token}`,
                },
                body: JSON.stringify({ refresh: refreshToken || '' }),
            });
        }
        finally {
            this.clearToken();
            localStorage.removeItem('nexuserp_refresh_token');
        }
    }
    /**
     * Register a new user account
     */
    async register(payload) {
        const res = await fetch(`${API_BASE}/auth/register/`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) {
            const err = typeof data === 'object' ? Object.values(data).flat().join(' ') : 'Registration failed';
            throw new Error(err || 'Registration failed');
        }
        const token = data.tokens?.access || data.access;
        const refresh = data.tokens?.refresh || data.refresh;
        if (token)
            this.setToken(token);
        if (refresh)
            localStorage.setItem('nexuserp_refresh_token', refresh);
        return data;
    }
    /**
     * Get current user profile
     */

    async getMe() {
        return this.request('/auth/me/');
    }
    /**
     * Send question to NexusERP AI Engine
     */
    async sendAIChat(question) {
        return this.request('/ai/chat/', {
            method: 'POST',
            body: JSON.stringify({ question }),
        });
    }
    async getAIHealth() {
        return this.request('/ai/health/').catch(() => ({
            ollama_available: false,
            model: 'qwen3:8b',
            status: 'offline',
        }));
    }
    // ─────────────────────────────────────────
    // EMPLOYEES
    // ─────────────────────────────────────────
    async getEmployees() {
        const data = await this.request('/employees/employees/');
        return Array.isArray(data) ? data : data.results || [];
    }
    async createEmployee(payload) {
        return this.request('/employees/employees/', {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async deactivateEmployee(id) {
        return this.request(`/employees/employees/${id}/`, {
            method: 'DELETE',
        });
    }
    async getDepartments() {
        const data = await this.request('/employees/departments/');
        return Array.isArray(data) ? data : data.results || [];
    }
    async getDesignations() {
        const data = await this.request('/employees/designations/');
        return Array.isArray(data) ? data : data.results || [];
    }
    // ─────────────────────────────────────────
    // ATTENDANCE
    // ─────────────────────────────────────────
    async getAttendanceDashboard() {
        return this.request('/attendance/reports/dashboard/');
    }
    async checkIn(employeeId, remarks) {
        const payload = {
            check_in: new Date().toISOString(),
            remarks: remarks || '',
        };
        if (employeeId)
            payload.employee = employeeId;
        return this.request('/attendance/check-in/', {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async checkOut(employeeId, remarks) {
        const payload = {
            check_out: new Date().toISOString(),
            remarks: remarks || '',
        };
        if (employeeId)
            payload.employee = employeeId;
        return this.request('/attendance/check-out/', {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async getDailyAttendance(dateStr) {
        const url = dateStr
            ? `/attendance/reports/daily/?date=${dateStr}`
            : `/attendance/reports/daily/`;
        const data = await this.request(url);
        return Array.isArray(data) ? data : data.results || [];
    }
    async getEmployeeAttendanceHistory(employeeId) {
        try {
            const data = await this.request(`/reports/attendance/history/${employeeId}/`);
            return Array.isArray(data) ? data : data.results || [];
        }
        catch {
            return [];
        }
    }
    // ─────────────────────────────────────────
    // LEAVE
    // ─────────────────────────────────────────
    async getLeaveRequests() {
        const data = await this.request('/leave/requests/');
        return Array.isArray(data) ? data : data.results || [];
    }
    async getLeaveTypes() {
        try {
            const data = await this.request('/leave/types/');
            return Array.isArray(data) ? data : data.results || [];
        }
        catch {
            return [];
        }
    }
    async getLeaveBalances() {
        try {
            const data = await this.request('/leave/balances/');
            return Array.isArray(data) ? data : data.results || [];
        }
        catch {
            return [];
        }
    }
    async applyLeave(payload) {
        return this.request('/leave/requests/apply/', {
            method: 'POST',
            body: JSON.stringify({
                is_half_day: false,
                ...payload,
            }),
        });
    }
    async approveLeave(id, reason) {
        return this.request(`/leave/requests/${id}/approve/`, {
            method: 'POST',
            body: JSON.stringify({ approval_reason: reason || 'Approved by admin' }),
        });
    }
    async rejectLeave(id, reason) {
        return this.request(`/leave/requests/${id}/reject/`, {
            method: 'POST',
            body: JSON.stringify({ approval_reason: reason || 'Rejected by admin' }),
        });
    }
    async cancelLeave(id, remarks = 'Cancelled by user') {
        return this.request(`/leave/requests/${id}/cancel/`, {
            method: 'POST',
            body: JSON.stringify({ remarks }),
        });
    }
    // ─────────────────────────────────────────
    // PAYROLL & INVENTORY & PAYMENTS
    // ─────────────────────────────────────────
    async getPayslips() {
        const data = await this.request('/payroll/my-payslips/');
        return Array.isArray(data) ? data : data.results || [];
    }
    async getPayrollCycles() {
        const data = await this.request('/payroll/cycles/list/');
        return Array.isArray(data) ? data : data.results || [];
    }
    async createPayrollCycle(payload) {
        return this.request('/payroll/cycles/', {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async activatePayrollCycle(cycleId) {
        return this.request(`/payroll/cycles/${cycleId}/activate/`, {
            method: 'POST',
            body: JSON.stringify({}),
        });
    }
    async getPayrollRuns(cycleId) {
        const data = await this.request(`/payroll/cycles/${cycleId}/runs/list/`);
        return Array.isArray(data) ? data : data.results || [];
    }
    async createPayrollRun(cycleId, description = '') {
        return this.request(`/payroll/cycles/${cycleId}/runs/`, {
            method: 'POST',
            body: JSON.stringify({ description }),
        });
    }
    async processPayrollRun(runId) {
        return this.request(`/payroll/runs/${runId}/process/`, {
            method: 'POST',
            body: JSON.stringify({}),
        });
    }
    async approvePayrollRun(runId) {
        return this.request(`/payroll/runs/${runId}/approve/`, {
            method: 'POST',
            body: JSON.stringify({}),
        });
    }
    async finalizePayrollRun(runId) {
        return this.request(`/payroll/runs/${runId}/finalize/`, {
            method: 'POST',
            body: JSON.stringify({}),
        });
    }
    async getRunPayslips(runId) {
        const data = await this.request(`/payroll/runs/${runId}/payslips/`);
        return Array.isArray(data) ? data : data.results || [];
    }
    async updateEmployeeSalary(employeeId, payload) {
        return this.request(`/payroll/employees/${employeeId}/salary/`, {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async adjustPayslip(payslipId, payload) {
        return this.request(`/payroll/payslips/${payslipId}/adjust/`, {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async deletePayrollAdjustment(adjustmentId) {
        return this.request(`/payroll/adjustments/${adjustmentId}/`, {
            method: 'DELETE',
        });
    }
    // ─────────────────────────────────────────
    // ROLES, PERMISSIONS & WORKSPACE USERS
    // ─────────────────────────────────────────
    async getPermissionsCatalog() {
        return this.request('/auth/permissions/');
    }
    async getRoles() {
        return this.request('/auth/roles/');
    }
    async createRole(payload) {
        return this.request('/auth/roles/', {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async updateRole(roleId, payload) {
        return this.request(`/auth/roles/${roleId}/`, {
            method: 'PATCH',
            body: JSON.stringify(payload),
        });
    }
    async getWorkspaceUsers() {
        return this.request('/auth/users/');
    }
    async createWorkspaceUser(payload) {
        return this.request('/auth/users/', {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async getAssets() {
        const data = await this.request('/inventory/assets/');
        return Array.isArray(data) ? data : data.results || [];
    }
    async getAssetCategories() {
        const data = await this.request('/inventory/categories/');
        return Array.isArray(data) ? data : data.results || [];
    }
    async createAssetCategory(payload) {
        return this.request('/inventory/categories/', {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async getVendors() {
        const data = await this.request('/inventory/vendors/');
        return Array.isArray(data) ? data : data.results || [];
    }
    async createVendor(payload) {
        return this.request('/inventory/vendors/', {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async createAsset(payload) {
        return this.request('/inventory/assets/create/', {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async assignAsset(assetId, payload) {
        return this.request(`/inventory/assets/${assetId}/assign/`, {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async returnAsset(assetId, payload = {}) {
        return this.request(`/inventory/assets/${assetId}/return/`, {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async scheduleAssetMaintenance(assetId, payload) {
        return this.request(`/inventory/assets/${assetId}/maintenance/schedule/`, {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async completeAssetMaintenance(maintenanceId, payload = {}) {
        return this.request(`/inventory/maintenance/${maintenanceId}/complete/`, {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async retireAsset(assetId, payload = {}) {
        return this.request(`/inventory/assets/${assetId}/retire/`, {
            method: 'POST',
            body: JSON.stringify(payload),
        });
    }
    async getAssetMaintenance() {
        const data = await this.request('/inventory/maintenance/');
        return Array.isArray(data) ? data : data.results || [];
    }
    async getPayments() {
        const data = await this.request('/payments/');
        return Array.isArray(data) ? data : data.results || [];
    }
    async getNotifications(unreadOnly = false) {
        const query = unreadOnly ? '?unread_only=true' : '';
        const data = await this.request(`/notifications/${query}`);
        return Array.isArray(data) ? data : data.results || [];
    }
    async getUnreadNotificationCount() {
        return this.request('/notifications/unread-count/').catch(() => ({ unread_count: 0 }));
    }
    async markNotificationRead(id) {
        return this.request(`/notifications/${id}/read/`, { method: 'PATCH' });
    }
    async markAllNotificationsRead() {
        return this.request('/notifications/mark-all-read/', { method: 'POST' });
    }
    async updateProfile(payload) {
        return this.request('/auth/me/update/', {
            method: 'PATCH',
            body: JSON.stringify(payload),
        });
    }
    async changePassword(oldPassword, newPassword, confirmPassword) {
        return this.request('/auth/change-password/', {
            method: 'POST',
            body: JSON.stringify({
                old_password: oldPassword,
                new_password: newPassword,
                confirm_password: confirmPassword,
                confirm_new_password: confirmPassword,
            }),
        });
    }
    // ─────────────────────────────────────────
    // REPORTS
    // ─────────────────────────────────────────
    async getEmployeeSummary() {
        return this.request('/reports/employees/summary/');
    }
    async getLeaveSummary() {
        return this.request('/reports/leave/summary/');
    }
    async getPayrollSummary() {
        return this.request('/reports/payroll/summary/');
    }
    async getInventorySummary() {
        return this.request('/reports/inventory/summary/');
    }
    async getPaymentSummary() {
        return this.request('/reports/payments/summary/');
    }
    async exportModule(moduleName, format = 'excel', _retried = false) {
        await this.ensureAuth();
        const headers = {};
        if (this.token) {
            headers['Authorization'] = `Bearer ${this.token}`;
        }
        const res = await fetch(`${API_BASE}/data-exchange/export/?module=${encodeURIComponent(moduleName)}&format=${encodeURIComponent(format)}`, {
            method: 'GET',
            headers,
        });
        if (res.status === 401 && !_retried) {
            const newToken = await this.refreshAccessToken();
            if (newToken) {
                return this.exportModule(moduleName, format, true);
            }
        }
        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            throw new Error(extractApiError(errData, res.status));
        }
        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `export_${moduleName}.${format === 'csv' ? 'csv' : 'xlsx'}`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
    }
}
export const api = new APIService();
