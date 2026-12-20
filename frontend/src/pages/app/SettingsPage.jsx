import React, { useEffect, useState } from 'react';
import { Card } from '../../components/ui/Card';
import { useAuth } from '../../context/AuthContext';
import { api } from '../../services/api';
import { Building2, ShieldCheck, User, KeyRound, CheckCircle2, AlertCircle, Hash, Users } from 'lucide-react';

export default function SettingsPage() {
    const { user, isAdmin, hasPerm, refreshUser } = useAuth();
    const canManageRoles = hasPerm('settings.permissions');

    // Profile form state
    const [username, setUsername] = useState(user?.username || '');
    const [phoneNumber, setPhoneNumber] = useState(user?.phone_number || '');
    const [profileSaving, setProfileSaving] = useState(false);
    const [profileMsg, setProfileMsg] = useState(null);

    // Password form state
    const [oldPassword, setOldPassword] = useState('');
    const [newPassword, setNewPassword] = useState('');
    const [confirmPassword, setConfirmPassword] = useState('');
    const [passwordSaving, setPasswordSaving] = useState(false);
    const [passwordMsg, setPasswordMsg] = useState(null);

    // Roles & Users state
    const [roles, setRoles] = useState([]);
    const [permCatalog, setPermCatalog] = useState([]);
    const [workspaceUsers, setWorkspaceUsers] = useState([]);
    const [roleForm, setRoleForm] = useState({ role_name: '', role_code: '', permission_codes: ['employee.view', 'reports.view'] });
    const [editRoleId, setEditRoleId] = useState('');
    const [editRolePerms, setEditRolePerms] = useState([]);
    const [permSearch, setPermSearch] = useState('');
    const [userForm, setUserForm] = useState({ email: '', username: '', password: '', role: '' });
    const [accessMsg, setAccessMsg] = useState(null);

    useEffect(() => {
        if (!canManageRoles) return;
        Promise.all([
            api.getRoles().catch(() => []),
            api.getPermissionsCatalog().catch(() => []),
            api.getWorkspaceUsers().catch(() => []),
        ]).then(([rList, pList, uList]) => {
            const safeRoles = Array.isArray(rList) ? rList : [];
            setRoles(safeRoles);
            setPermCatalog(Array.isArray(pList) ? pList : []);
            setWorkspaceUsers(Array.isArray(uList) ? uList : []);
            if (safeRoles.length > 0) {
                setUserForm((prev) => ({ ...prev, role: prev.role || String(safeRoles[0].id) }));
                const nonAdmin = safeRoles.find((r) => r.role_code !== 'ADMIN') || safeRoles[0];
                setEditRoleId((prev) => prev || String(nonAdmin.id));
                setEditRolePerms(Array.isArray(nonAdmin.permissions) ? nonAdmin.permissions : []);
            }
        });
    }, [canManageRoles]);

    const handleCreateRole = async (e) => {
        e.preventDefault();
        setAccessMsg(null);
        try {
            await api.createRole(roleForm);
            setRoleForm({ role_name: '', role_code: '', permission_codes: [] });
            const rList = await api.getRoles();
            setRoles(Array.isArray(rList) ? rList : []);
            setAccessMsg({ type: 'success', text: 'Custom role created successfully.' });
        } catch (err) {
            setAccessMsg({ type: 'error', text: err?.message || 'Failed to create role.' });
        }
    };

    const handleCreateWorkspaceUser = async (e) => {
        e.preventDefault();
        setAccessMsg(null);
        try {
            await api.createWorkspaceUser({ ...userForm, role: Number(userForm.role) });
            setUserForm({ email: '', username: '', password: '', role: roles[0]?.id ? String(roles[0].id) : '' });
            const uList = await api.getWorkspaceUsers();
            setWorkspaceUsers(Array.isArray(uList) ? uList : []);
            setAccessMsg({ type: 'success', text: 'Workspace user created with assigned role.' });
        } catch (err) {
            setAccessMsg({ type: 'error', text: err?.message || 'Failed to create user.' });
        }
    };

    const toggleRolePerm = (code) => {
        setRoleForm((prev) => ({
            ...prev,
            permission_codes: prev.permission_codes.includes(code)
                ? prev.permission_codes.filter((c) => c !== code)
                : [...prev.permission_codes, code],
        }));
    };

    const handleSelectEditRole = (idStr) => {
        setEditRoleId(idStr);
        const target = roles.find((r) => String(r.id) === String(idStr));
        setEditRolePerms(Array.isArray(target?.permissions) ? target.permissions : []);
    };

    const toggleEditRolePerm = (code) => {
        setEditRolePerms((prev) => (prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]));
    };

    const handleSaveRolePermissions = async (e) => {
        e.preventDefault();
        if (!editRoleId) return;
        setAccessMsg(null);
        try {
            await api.updateRole(Number(editRoleId), { permission_codes: editRolePerms });
            const rList = await api.getRoles();
            setRoles(Array.isArray(rList) ? rList : []);
            if (refreshUser) await refreshUser();
            setAccessMsg({ type: 'success', text: 'Role permissions updated successfully.' });
        } catch (err) {
            setAccessMsg({ type: 'error', text: err?.message || 'Failed to update role permissions.' });
        }
    };

    const handleUpdateProfile = async (e) => {
        e.preventDefault();
        setProfileSaving(true);
        setProfileMsg(null);
        try {
            const res = await api.updateProfile({
                username: username.trim(),
                phone_number: phoneNumber.trim(),
            });
            setProfileMsg({ type: 'success', text: res?.message || 'Profile updated successfully.' });
            if (refreshUser) await refreshUser();
        } catch (err) {
            setProfileMsg({ type: 'error', text: err?.message || 'Failed to update profile.' });
        } finally {
            setProfileSaving(false);
        }
    };

    const handleChangePassword = async (e) => {
        e.preventDefault();
        if (newPassword !== confirmPassword) {
            setPasswordMsg({ type: 'error', text: 'New passwords do not match.' });
            return;
        }
        if (newPassword.length < 8) {
            setPasswordMsg({ type: 'error', text: 'New password must be at least 8 characters long.' });
            return;
        }
        setPasswordSaving(true);
        setPasswordMsg(null);
        try {
            const res = await api.changePassword(oldPassword, newPassword, confirmPassword);
            setPasswordMsg({ type: 'success', text: res?.message || 'Password updated successfully.' });
            setOldPassword('');
            setNewPassword('');
            setConfirmPassword('');
        } catch (err) {
            setPasswordMsg({ type: 'error', text: err?.message || 'Failed to change password.' });
        } finally {
            setPasswordSaving(false);
        }
    };

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 28, maxWidth: 960 }}>
            <div>
                <h1 className="heading-lg" style={{ fontSize: 28, marginBottom: 4 }}>Company & Account Settings</h1>
                <p className="body-md" style={{ color: '#767676' }}>
                    Manage enterprise credentials, security settings, and profile information.
                </p>
            </div>

            {/* Overview Card */}
            <Card>
                <h3 style={{ fontSize: 17, fontWeight: 700, margin: '0 0 16px', color: '#111' }}>
                    Active Organization & Identity
                </h3>
                
                <div style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
                    gap: 20,
                    background: '#fafafa',
                    padding: 20,
                    borderRadius: 6,
                    border: '1px solid #ebebeb'
                }}>
                    <div>
                        <div style={{ fontSize: 11, textTransform: 'uppercase', color: '#767676', fontWeight: 700, letterSpacing: '0.04em' }}>
                            Organization
                        </div>
                        <div style={{ fontSize: 15, fontWeight: 600, color: '#000', marginTop: 6, display: 'flex', alignItems: 'center', gap: 8 }}>
                            <Building2 size={16} color="#000" />
                            <span>{user?.company_name || 'Enterprise Workspace'}</span>
                        </div>
                    </div>

                    <div>
                        <div style={{ fontSize: 11, textTransform: 'uppercase', color: '#767676', fontWeight: 700, letterSpacing: '0.04em' }}>
                            Role & Authority
                        </div>
                        <div style={{ fontSize: 15, fontWeight: 600, color: '#000', marginTop: 6, display: 'flex', alignItems: 'center', gap: 8 }}>
                            <ShieldCheck size={16} color="#15803d" />
                            <span>{user?.role_name || (isAdmin ? 'Admin' : 'Employee')}</span>
                            {user?.role_code && (
                                <span style={{
                                    fontSize: 10,
                                    fontWeight: 700,
                                    padding: '2px 6px',
                                    background: '#e0f2fe',
                                    color: '#0369a1',
                                    borderRadius: 4
                                }}>
                                    {user.role_code}
                                </span>
                            )}
                        </div>
                    </div>

                    <div>
                        <div style={{ fontSize: 11, textTransform: 'uppercase', color: '#767676', fontWeight: 700, letterSpacing: '0.04em' }}>
                            Employee Code
                        </div>
                        <div style={{ fontSize: 15, fontWeight: 600, color: '#000', marginTop: 6, display: 'flex', alignItems: 'center', gap: 8 }}>
                            <Hash size={16} color="#6b7280" />
                            <span>{user?.employee_code || (user?.employee_id ? `EMP-${user.employee_id}` : 'Workspace Founder')}</span>
                        </div>
                    </div>

                    <div>
                        <div style={{ fontSize: 11, textTransform: 'uppercase', color: '#767676', fontWeight: 700, letterSpacing: '0.04em' }}>
                            Account Status
                        </div>
                        <div style={{ fontSize: 14, fontWeight: 600, color: '#15803d', marginTop: 6, display: 'flex', alignItems: 'center', gap: 6 }}>
                            <CheckCircle2 size={16} color="#15803d" />
                            <span>Active & Verified</span>
                        </div>
                    </div>
                </div>
            </Card>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: 24 }}>
                {/* Profile Form */}
                <Card>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 16 }}>
                        <User size={18} color="#000" />
                        <h3 style={{ fontSize: 16, fontWeight: 700, margin: 0, color: '#111' }}>
                            Personal Profile
                        </h3>
                    </div>

                    {profileMsg && (
                        <div style={{
                            padding: '10px 14px',
                            borderRadius: 6,
                            marginBottom: 16,
                            fontSize: 13,
                            display: 'flex',
                            alignItems: 'center',
                            gap: 8,
                            background: profileMsg.type === 'success' ? '#f0fdf4' : '#fef2f2',
                            color: profileMsg.type === 'success' ? '#15803d' : '#b91c1c',
                            border: `1px solid ${profileMsg.type === 'success' ? '#bbf7d0' : '#fecaca'}`
                        }}>
                            {profileMsg.type === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
                            {profileMsg.text}
                        </div>
                    )}

                    <form onSubmit={handleUpdateProfile} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                        <div>
                            <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#4b5563', marginBottom: 4 }}>
                                Work Email (Locked)
                            </label>
                            <input
                                type="email"
                                value={user?.email || ''}
                                disabled
                                style={{
                                    width: '100%',
                                    padding: '9px 12px',
                                    borderRadius: 6,
                                    border: '1px solid #d1d5db',
                                    background: '#f3f4f6',
                                    color: '#6b7280',
                                    fontSize: 14,
                                    boxSizing: 'border-box'
                                }}
                            />
                        </div>

                        <div>
                            <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#4b5563', marginBottom: 4 }}>
                                Username
                            </label>
                            <input
                                type="text"
                                required
                                minLength={5}
                                value={username}
                                onChange={(e) => setUsername(e.target.value)}
                                style={{
                                    width: '100%',
                                    padding: '9px 12px',
                                    borderRadius: 6,
                                    border: '1px solid #d1d5db',
                                    fontSize: 14,
                                    boxSizing: 'border-box'
                                }}
                            />
                        </div>

                        <div>
                            <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#4b5563', marginBottom: 4 }}>
                                Phone Number
                            </label>
                            <input
                                type="tel"
                                value={phoneNumber}
                                onChange={(e) => setPhoneNumber(e.target.value)}
                                placeholder="+91 98765 43210"
                                style={{
                                    width: '100%',
                                    padding: '9px 12px',
                                    borderRadius: 6,
                                    border: '1px solid #d1d5db',
                                    fontSize: 14,
                                    boxSizing: 'border-box'
                                }}
                            />
                        </div>

                        <button
                            type="submit"
                            disabled={profileSaving}
                            style={{
                                marginTop: 8,
                                padding: '10px 16px',
                                background: '#000000',
                                color: '#ffffff',
                                border: 'none',
                                borderRadius: 6,
                                fontSize: 13,
                                fontWeight: 600,
                                cursor: profileSaving ? 'not-allowed' : 'pointer',
                                opacity: profileSaving ? 0.7 : 1,
                                transition: 'opacity 0.15s ease'
                            }}
                        >
                            {profileSaving ? 'Saving Changes...' : 'Save Profile Changes'}
                        </button>
                    </form>
                </Card>

                {/* Password / Security Form */}
                <Card>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 16 }}>
                        <KeyRound size={18} color="#000" />
                        <h3 style={{ fontSize: 16, fontWeight: 700, margin: 0, color: '#111' }}>
                            Security & Credentials
                        </h3>
                    </div>

                    {passwordMsg && (
                        <div style={{
                            padding: '10px 14px',
                            borderRadius: 6,
                            marginBottom: 16,
                            fontSize: 13,
                            display: 'flex',
                            alignItems: 'center',
                            gap: 8,
                            background: passwordMsg.type === 'success' ? '#f0fdf4' : '#fef2f2',
                            color: passwordMsg.type === 'success' ? '#15803d' : '#b91c1c',
                            border: `1px solid ${passwordMsg.type === 'success' ? '#bbf7d0' : '#fecaca'}`
                        }}>
                            {passwordMsg.type === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
                            {passwordMsg.text}
                        </div>
                    )}

                    <form onSubmit={handleChangePassword} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                        <div>
                            <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#4b5563', marginBottom: 4 }}>
                                Current Password
                            </label>
                            <input
                                type="password"
                                required
                                value={oldPassword}
                                onChange={(e) => setOldPassword(e.target.value)}
                                style={{
                                    width: '100%',
                                    padding: '9px 12px',
                                    borderRadius: 6,
                                    border: '1px solid #d1d5db',
                                    fontSize: 14,
                                    boxSizing: 'border-box'
                                }}
                            />
                        </div>

                        <div>
                            <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#4b5563', marginBottom: 4 }}>
                                New Password
                            </label>
                            <input
                                type="password"
                                required
                                minLength={8}
                                value={newPassword}
                                onChange={(e) => setNewPassword(e.target.value)}
                                style={{
                                    width: '100%',
                                    padding: '9px 12px',
                                    borderRadius: 6,
                                    border: '1px solid #d1d5db',
                                    fontSize: 14,
                                    boxSizing: 'border-box'
                                }}
                            />
                        </div>

                        <div>
                            <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#4b5563', marginBottom: 4 }}>
                                Confirm New Password
                            </label>
                            <input
                                type="password"
                                required
                                minLength={8}
                                value={confirmPassword}
                                onChange={(e) => setConfirmPassword(e.target.value)}
                                style={{
                                    width: '100%',
                                    padding: '9px 12px',
                                    borderRadius: 6,
                                    border: '1px solid #d1d5db',
                                    fontSize: 14,
                                    boxSizing: 'border-box'
                                }}
                            />
                        </div>

                        <button
                            type="submit"
                            disabled={passwordSaving}
                            style={{
                                marginTop: 8,
                                padding: '10px 16px',
                                background: '#111827',
                                color: '#ffffff',
                                border: 'none',
                                borderRadius: 6,
                                fontSize: 13,
                                fontWeight: 600,
                                cursor: passwordSaving ? 'not-allowed' : 'pointer',
                                opacity: passwordSaving ? 0.7 : 1,
                                transition: 'opacity 0.15s ease'
                            }}
                        >
                            {passwordSaving ? 'Updating Password...' : 'Update Password'}
                        </button>
                    </form>
                </Card>
            </div>

            {canManageRoles && (
                <Card>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 16 }}>
                        <Users size={18} color="#111" />
                        <h3 style={{ fontSize: 17, fontWeight: 700, margin: 0, color: '#111' }}>
                            Roles, Custom Permissions & Workspace Access
                        </h3>
                    </div>
                    {accessMsg && (
                        <div style={{ padding: '10px 14px', marginBottom: 16, borderRadius: 6, background: accessMsg.type === 'success' ? '#f0fdf4' : '#fef2f2', color: accessMsg.type === 'success' ? '#166534' : '#991b1b', fontSize: 13 }}>
                            {accessMsg.text}
                        </div>
                    )}
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: 24 }}>
                        <form onSubmit={handleCreateRole} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                            <div style={{ fontSize: 14, fontWeight: 700 }}>Create Custom Role ({roles.length} active)</div>
                            <input type="text" required placeholder="Role Name (e.g. Payroll Auditor)" value={roleForm.role_name} onChange={(e) => setRoleForm({ ...roleForm, role_name: e.target.value })} style={{ padding: '9px 12px', borderRadius: 6, border: '1px solid #d1d5db', fontSize: 13 }} />
                            <input type="text" required placeholder="Role Code (e.g. AUDITOR)" value={roleForm.role_code} onChange={(e) => setRoleForm({ ...roleForm, role_code: e.target.value.toUpperCase() })} style={{ padding: '9px 12px', borderRadius: 6, border: '1px solid #d1d5db', fontSize: 13 }} />
                            <div style={{ maxHeight: 130, overflowY: 'auto', border: '1px solid #e5e7eb', padding: 8, borderRadius: 6, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, fontSize: 12 }}>
                                {permCatalog.map((p) => (
                                    <label key={p.permission_code} style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
                                        <input type="checkbox" checked={roleForm.permission_codes.includes(p.permission_code)} onChange={() => toggleRolePerm(p.permission_code)} />
                                        <span>{p.permission_code}</span>
                                    </label>
                                ))}
                            </div>
                            <button type="submit" style={{ padding: '10px 16px', background: '#111827', color: '#fff', border: 'none', borderRadius: 6, fontSize: 13, fontWeight: 600, cursor: 'pointer' }}>
                                Create Role
                            </button>
                        </form>

                        <form onSubmit={handleCreateWorkspaceUser} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                            <div style={{ fontSize: 14, fontWeight: 700 }}>Create Workspace User ({workspaceUsers.length} users)</div>
                            <input type="email" required placeholder="Work Email" value={userForm.email} onChange={(e) => setUserForm({ ...userForm, email: e.target.value })} style={{ padding: '9px 12px', borderRadius: 6, border: '1px solid #d1d5db', fontSize: 13 }} />
                            <input type="text" required placeholder="Username" value={userForm.username} onChange={(e) => setUserForm({ ...userForm, username: e.target.value })} style={{ padding: '9px 12px', borderRadius: 6, border: '1px solid #d1d5db', fontSize: 13 }} />
                            <input type="password" required minLength={8} placeholder="Temporary Password" value={userForm.password} onChange={(e) => setUserForm({ ...userForm, password: e.target.value })} style={{ padding: '9px 12px', borderRadius: 6, border: '1px solid #d1d5db', fontSize: 13 }} />
                            <select required value={userForm.role} onChange={(e) => setUserForm({ ...userForm, role: e.target.value })} style={{ padding: '9px 12px', borderRadius: 6, border: '1px solid #d1d5db', fontSize: 13 }}>
                                {roles.map((r) => (
                                    <option key={r.id} value={r.id}>{r.role_name} ({r.role_code})</option>
                                ))}
                            </select>
                            <button type="submit" style={{ padding: '10px 16px', background: '#111827', color: '#fff', border: 'none', borderRadius: 6, fontSize: 13, fontWeight: 600, cursor: 'pointer' }}>
                                Create User
                            </button>
                        </form>
                    </div>

                    <form onSubmit={handleSaveRolePermissions} style={{ marginTop: 24, paddingTop: 20, borderTop: '1px solid #e5e7eb', display: 'flex', flexDirection: 'column', gap: 12 }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
                            <div>
                                <div style={{ fontSize: 14, fontWeight: 700 }}>Manage Role Permissions (Grant / Revoke Access)</div>
                                <div style={{ fontSize: 12, color: '#6b7280' }}>Founder/Admin controls module access (e.g. inventory.view, inventory.create, inventory.update) per role.</div>
                            </div>
                            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                                <select value={editRoleId} onChange={(e) => handleSelectEditRole(e.target.value)} style={{ padding: '8px 12px', borderRadius: 6, border: '1px solid #d1d5db', fontSize: 13 }}>
                                    {roles.map((r) => (
                                        <option key={r.id} value={r.id}>{r.role_name} ({r.role_code})</option>
                                    ))}
                                </select>
                                <input type="text" placeholder="Filter permissions (e.g. inventory)" value={permSearch} onChange={(e) => setPermSearch(e.target.value)} style={{ padding: '8px 12px', borderRadius: 6, border: '1px solid #d1d5db', fontSize: 13 }} />
                            </div>
                        </div>
                        <div style={{ maxHeight: 160, overflowY: 'auto', border: '1px solid #e5e7eb', padding: 10, borderRadius: 6, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))', gap: 8, fontSize: 12 }}>
                            {permCatalog
                                .filter((p) => !permSearch.trim() || p.permission_code.toLowerCase().includes(permSearch.trim().toLowerCase()))
                                .map((p) => (
                                    <label key={p.permission_code} style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
                                        <input type="checkbox" checked={editRolePerms.includes(p.permission_code)} onChange={() => toggleEditRolePerm(p.permission_code)} />
                                        <span>{p.permission_code}</span>
                                    </label>
                                ))}
                        </div>
                        <div>
                            <button type="submit" style={{ padding: '10px 18px', background: '#000000', color: '#fff', border: 'none', borderRadius: 6, fontSize: 13, fontWeight: 600, cursor: 'pointer' }}>
                                Save Role Permissions
                            </button>
                        </div>
                    </form>
                </Card>
            )}
        </div>
    );
}
