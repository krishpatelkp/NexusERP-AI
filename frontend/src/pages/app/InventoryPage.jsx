import React, { useCallback, useEffect, useState } from 'react';
import { api, getLocalDateString } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { Plus, Search, UserCheck, RotateCcw, Wrench, Archive, CheckCircle2, AlertCircle, X } from 'lucide-react';

export default function InventoryPage() {
    const { hasPerm } = useAuth();
    const canViewInventory = hasPerm('inventory.view');
    const canCreateInventory = hasPerm('inventory.create');
    const canUpdateInventory = hasPerm('inventory.update');
    const canViewEmployees = hasPerm('employee.view');

    const [assets, setAssets] = useState([]);
    const [categories, setCategories] = useState([]);
    const [vendors, setVendors] = useState([]);
    const [employees, setEmployees] = useState([]);
    const [maintenanceList, setMaintenanceList] = useState([]);
    const [loading, setLoading] = useState(true);

    const [activeTab, setActiveTab] = useState('assets');
    const [search, setSearch] = useState('');
    const [statusFilter, setStatusFilter] = useState('ALL');
    const [feedback, setFeedback] = useState(null);
    const [submitting, setSubmitting] = useState(false);

    // Modals
    const [addAssetOpen, setAddAssetOpen] = useState(false);
    const [addCatOpen, setAddCatOpen] = useState(false);
    const [addVendorOpen, setAddVendorOpen] = useState(false);
    const [assignTarget, setAssignTarget] = useState(null);
    const [returnTarget, setReturnTarget] = useState(null);
    const [maintTarget, setMaintTarget] = useState(null);

    const [assetForm, setAssetForm] = useState({
        category: '',
        vendor: '',
        asset_tag: '',
        name: '',
        brand: '',
        model: '',
        serial_number: '',
        purchase_cost: '',
        purchase_date: getLocalDateString(),
        condition: 'New',
        location: 'Bengaluru HQ',
        notes: '',
    });
    const [catForm, setCatForm] = useState({ name: '', description: '' });
    const [vendorForm, setVendorForm] = useState({ name: '', contact_person: '', email: '', phone: '' });
    const [assignForm, setAssignForm] = useState({ employee: '', assigned_date: getLocalDateString(), assigned_condition: 'Good', remarks: '' });
    const [returnForm, setReturnForm] = useState({ returned_date: getLocalDateString(), returned_condition: 'Good', remarks: '' });
    const [maintForm, setMaintForm] = useState({ maintenance_type: 'Repair', description: '', vendor: '', cost: '', scheduled_date: getLocalDateString() });

    const loadInventory = useCallback(async () => {
        setLoading(true);
        try {
            const assetList = await api.getAssets().catch(() => []);
            setAssets(assetList);

            if (canViewInventory) {
                const [catList, venList, maintData, empList] = await Promise.all([
                    api.getAssetCategories().catch(() => []),
                    api.getVendors().catch(() => []),
                    api.getAssetMaintenance().catch(() => []),
                    canViewEmployees ? api.getEmployees().catch(() => []) : Promise.resolve([]),
                ]);
                setCategories(catList);
                setVendors(venList);
                setMaintenanceList(maintData);
                setEmployees(empList);
                if (catList.length > 0) {
                    setAssetForm((prev) => ({ ...prev, category: prev.category || String(catList[0].id) }));
                }
                if (empList.length > 0) {
                    setAssignForm((prev) => ({ ...prev, employee: prev.employee || String(empList[0].id) }));
                }
            }
        }
        finally {
            setLoading(false);
        }
    }, [canViewInventory, canViewEmployees]);

    useEffect(() => {
        loadInventory();
    }, [loadInventory]);

    const renderStatusBadge = (status) => {
        const st = (status || 'AVAILABLE').toUpperCase();
        if (st === 'AVAILABLE' || st === 'COMPLETED') {
            return (<span style={{ padding: '3px 8px', background: '#E6F4EA', color: '#137333', fontSize: 11, fontWeight: 700 }}>
          {status || 'Available'}
        </span>);
        }
        if (st === 'ASSIGNED') {
            return (<span style={{ padding: '3px 8px', background: '#E8F0FE', color: '#1A73E8', fontSize: 11, fontWeight: 700 }}>
          Assigned
        </span>);
        }
        if (st.includes('MAINTENANCE') || st === 'SCHEDULED' || st === 'IN PROGRESS') {
            return (<span style={{ padding: '3px 8px', background: '#FEF7E0', color: '#B06000', fontSize: 11, fontWeight: 700 }}>
          {status}
        </span>);
        }
        return (<span style={{ padding: '3px 8px', background: '#F1F3F4', color: '#3C4043', fontSize: 11, fontWeight: 700 }}>
        {status || 'Retired'}
      </span>);
    };

    const handleCreateCategory = async (e) => {
        e.preventDefault();
        setSubmitting(true);
        setFeedback(null);
        try {
            const created = await api.createAssetCategory({ name: catForm.name.trim(), description: catForm.description.trim() });
            setCatForm({ name: '', description: '' });
            setAddCatOpen(false);
            await loadInventory();
            if (created?.id) {
                setAssetForm((prev) => ({ ...prev, category: String(created.id) }));
            }
            setFeedback({ type: 'success', text: `Category "${created?.name || 'New'}" created.` });
        }
        catch (err) {
            setFeedback({ type: 'error', text: err.message || 'Failed to create category.' });
        }
        finally {
            setSubmitting(false);
        }
    };

    const handleCreateVendor = async (e) => {
        e.preventDefault();
        setSubmitting(true);
        setFeedback(null);
        try {
            const created = await api.createVendor({
                name: vendorForm.name.trim(),
                contact_person: vendorForm.contact_person.trim(),
                email: vendorForm.email.trim(),
                phone: vendorForm.phone.trim(),
            });
            setVendorForm({ name: '', contact_person: '', email: '', phone: '' });
            setAddVendorOpen(false);
            await loadInventory();
            if (created?.id) {
                setAssetForm((prev) => ({ ...prev, vendor: String(created.id) }));
            }
            setFeedback({ type: 'success', text: `Vendor "${created?.name || 'New'}" added.` });
        }
        catch (err) {
            setFeedback({ type: 'error', text: err.message || 'Failed to create vendor.' });
        }
        finally {
            setSubmitting(false);
        }
    };

    const handleCreateAsset = async (e) => {
        e.preventDefault();
        setSubmitting(true);
        setFeedback(null);
        try {
            const payload = {
                category: Number(assetForm.category),
                vendor: assetForm.vendor ? Number(assetForm.vendor) : null,
                asset_tag: assetForm.asset_tag.trim(),
                name: assetForm.name.trim(),
                brand: assetForm.brand.trim(),
                model: assetForm.model.trim(),
                serial_number: assetForm.serial_number.trim(),
                purchase_cost: assetForm.purchase_cost ? String(assetForm.purchase_cost) : null,
                purchase_date: assetForm.purchase_date || null,
                condition: assetForm.condition,
                location: assetForm.location.trim(),
                notes: assetForm.notes.trim(),
            };
            await api.createAsset(payload);
            setAddAssetOpen(false);
            setAssetForm((prev) => ({
                ...prev,
                asset_tag: '',
                name: '',
                brand: '',
                model: '',
                serial_number: '',
                purchase_cost: '',
                notes: '',
            }));
            setFeedback({ type: 'success', text: 'Inventory item added to company registry.' });
            await loadInventory();
        }
        catch (err) {
            setFeedback({ type: 'error', text: err.message || 'Failed to create asset.' });
        }
        finally {
            setSubmitting(false);
        }
    };

    const handleAssignSubmit = async (e) => {
        e.preventDefault();
        if (!assignTarget) return;
        setSubmitting(true);
        setFeedback(null);
        try {
            await api.assignAsset(assignTarget.id, {
                employee: Number(assignForm.employee),
                assigned_date: assignForm.assigned_date || null,
                assigned_condition: assignForm.assigned_condition,
                remarks: assignForm.remarks.trim(),
            });
            setAssignTarget(null);
            setAssignForm((prev) => ({ ...prev, remarks: '' }));
            setFeedback({ type: 'success', text: `Asset ${assignTarget.asset_tag} assigned cleanly.` });
            await loadInventory();
        }
        catch (err) {
            setFeedback({ type: 'error', text: err.message || 'Failed to assign asset.' });
        }
        finally {
            setSubmitting(false);
        }
    };

    const handleReturnSubmit = async (e) => {
        e.preventDefault();
        if (!returnTarget) return;
        setSubmitting(true);
        setFeedback(null);
        try {
            await api.returnAsset(returnTarget.id, {
                returned_date: returnForm.returned_date || null,
                returned_condition: returnForm.returned_condition,
                remarks: returnForm.remarks.trim(),
            });
            setReturnTarget(null);
            setReturnForm((prev) => ({ ...prev, remarks: '' }));
            setFeedback({ type: 'success', text: `Asset ${returnTarget.asset_tag} marked returned and Available.` });
            await loadInventory();
        }
        catch (err) {
            setFeedback({ type: 'error', text: err.message || 'Failed to return asset.' });
        }
        finally {
            setSubmitting(false);
        }
    };

    const handleMaintSubmit = async (e) => {
        e.preventDefault();
        if (!maintTarget) return;
        setSubmitting(true);
        setFeedback(null);
        try {
            await api.scheduleAssetMaintenance(maintTarget.id, {
                maintenance_type: maintForm.maintenance_type,
                description: maintForm.description.trim(),
                vendor: maintForm.vendor ? Number(maintForm.vendor) : null,
                cost: maintForm.cost ? String(maintForm.cost) : null,
                scheduled_date: maintForm.scheduled_date || null,
            });
            setMaintTarget(null);
            setMaintForm((prev) => ({ ...prev, description: '', cost: '' }));
            setFeedback({ type: 'success', text: `Maintenance scheduled for ${maintTarget.asset_tag}.` });
            await loadInventory();
        }
        catch (err) {
            setFeedback({ type: 'error', text: err.message || 'Failed to schedule maintenance.' });
        }
        finally {
            setSubmitting(false);
        }
    };

    const handleCompleteMaintenance = async (maintId) => {
        setFeedback(null);
        try {
            await api.completeAssetMaintenance(maintId, { asset_status: 'Available' });
            setFeedback({ type: 'success', text: 'Maintenance completed and asset restored to Available.' });
            await loadInventory();
        }
        catch (err) {
            setFeedback({ type: 'error', text: err.message || 'Failed to complete maintenance.' });
        }
    };

    const handleRetire = async (asset) => {
        setFeedback(null);
        try {
            await api.retireAsset(asset.id, { notes: 'Retired via Inventory Ledger' });
            setFeedback({ type: 'success', text: `Asset ${asset.asset_tag} retired.` });
            await loadInventory();
        }
        catch (err) {
            setFeedback({ type: 'error', text: err.message || 'Failed to retire asset.' });
        }
    };

    const totalAssets = assets.length;
    const availableCount = assets.filter((a) => (a.status || '').toUpperCase() === 'AVAILABLE').length;
    const assignedCount = assets.filter((a) => (a.status || '').toUpperCase() === 'ASSIGNED').length;
    const maintenanceCount = assets.filter((a) => (a.status || '').toUpperCase().includes('MAINTENANCE')).length;

    const filteredAssets = assets.filter((a) => {
        const term = search.trim().toLowerCase();
        const matchesTerm = !term ||
            `${a.asset_tag || ''} ${a.name || ''} ${a.category_name || ''} ${a.assigned_to_name || ''} ${a.vendor_name || ''} ${a.brand || ''}`
                .toLowerCase()
                .includes(term);
        const st = (a.status || '').toUpperCase();
        const matchesStatus = statusFilter === 'ALL' || st === statusFilter.toUpperCase();
        return matchesTerm && matchesStatus;
    });

    // ─────────────────────────────────────────
    // COMPANY INVENTORY VIEW (Requires inventory.view granted by Admin/Founder)
    // ─────────────────────────────────────────
    if (canViewInventory) {
        return (<div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16 }}>
          <div>
            <h1 className="heading-lg" style={{ fontSize: 28, marginBottom: 4 }}>Hardware & Software Inventory</h1>
            <p className="body-md" style={{ color: '#767676' }}>Company-isolated asset registry, employee allocations, vendors, and maintenance cycles.</p>
          </div>
          {canCreateInventory && (<div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button onClick={() => setAddCatOpen(true)} style={{ padding: '10px 14px', background: '#ffffff', color: '#000000', border: '1px solid #000000', fontSize: 12, fontWeight: 700, cursor: 'pointer', borderRadius: 0 }}>
                + Category
              </button>
              <button onClick={() => setAddVendorOpen(true)} style={{ padding: '10px 14px', background: '#ffffff', color: '#000000', border: '1px solid #000000', fontSize: 12, fontWeight: 700, cursor: 'pointer', borderRadius: 0 }}>
                + Vendor
              </button>
              <button onClick={() => setAddAssetOpen(true)} style={{
                padding: '10px 18px', background: '#000000', color: '#ffffff', border: 'none',
                fontSize: 13, fontWeight: 700, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 8, borderRadius: 0,
            }}>
                <Plus size={16}/> Add Inventory Item
              </button>
            </div>)}
        </div>

        {feedback && (<div style={{
                padding: '12px 16px',
                background: feedback.type === 'success' ? '#E6F4EA' : '#FCE8E6',
                border: `1px solid ${feedback.type === 'success' ? '#CEEAD6' : '#F5C2C7'}`,
                color: feedback.type === 'success' ? '#137333' : '#C5221F',
                fontSize: 13, fontWeight: 600, display: 'flex', alignItems: 'center', gap: 8,
            }}>
            {feedback.type === 'success' ? <CheckCircle2 size={16}/> : <AlertCircle size={16}/>}
            <span>{feedback.text}</span>
          </div>)}

        {/* Section 1 — Summary Cards (4 Cards) */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 20 }}>
          <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24, borderRadius: 0 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: '#767676', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
              Total Assets
            </div>
            <div style={{ fontSize: 32, fontWeight: 700, color: '#000000', lineHeight: 1, marginBottom: 8 }}>
              {totalAssets}
            </div>
            <div style={{ fontSize: 13, color: '#767676' }}>In Company Registry</div>
          </div>

          <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24, borderRadius: 0 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: '#767676', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
              Available
            </div>
            <div style={{ fontSize: 32, fontWeight: 700, color: '#000000', lineHeight: 1, marginBottom: 8 }}>
              {availableCount}
            </div>
            <div style={{ fontSize: 13, color: '#137333', fontWeight: 600 }}>Ready for Allocation</div>
          </div>

          <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24, borderRadius: 0 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: '#767676', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
              Assigned
            </div>
            <div style={{ fontSize: 32, fontWeight: 700, color: '#000000', lineHeight: 1, marginBottom: 8 }}>
              {assignedCount}
            </div>
            <div style={{ fontSize: 13, color: '#1A73E8', fontWeight: 600 }}>Active Personnel Hardware</div>
          </div>

          <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24, borderRadius: 0 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: '#767676', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
              Under Maintenance
            </div>
            <div style={{ fontSize: 32, fontWeight: 700, color: '#000000', lineHeight: 1, marginBottom: 8 }}>
              {maintenanceCount}
            </div>
            <div style={{ fontSize: 13, color: '#B06000', fontWeight: 600 }}>In Repair Service</div>
          </div>
        </div>

        {/* Tabs & Search */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
          <div style={{ display: 'flex', gap: 8 }}>
            <button onClick={() => setActiveTab('assets')} style={{
                padding: '10px 18px', background: activeTab === 'assets' ? '#000000' : '#ffffff',
                color: activeTab === 'assets' ? '#ffffff' : '#000000', border: '1px solid #E6E6E6',
                fontSize: 13, fontWeight: 700, cursor: 'pointer', borderRadius: 0,
            }}>
              Asset Registry ({assets.length})
            </button>
            <button onClick={() => setActiveTab('maintenance')} style={{
                padding: '10px 18px', background: activeTab === 'maintenance' ? '#000000' : '#ffffff',
                color: activeTab === 'maintenance' ? '#ffffff' : '#000000', border: '1px solid #E6E6E6',
                fontSize: 13, fontWeight: 700, cursor: 'pointer', borderRadius: 0,
            }}>
              Maintenance Logs ({maintenanceList.length})
            </button>
          </div>

          {activeTab === 'assets' && (<div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, background: '#ffffff', border: '1px solid #E6E6E6', padding: '8px 12px', minWidth: 230 }}>
                <Search size={15} color="#767676"/>
                <input type="text" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search tag, item, assignee..." style={{ border: 'none', outline: 'none', fontSize: 13, width: '100%' }}/>
              </div>
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} style={{ padding: '8px 12px', background: '#ffffff', border: '1px solid #E6E6E6', fontSize: 13 }}>
                <option value="ALL">All Statuses</option>
                <option value="Available">Available</option>
                <option value="Assigned">Assigned</option>
                <option value="Maintenance">Maintenance</option>
                <option value="Retired">Retired</option>
              </select>
            </div>)}
        </div>

        {/* Asset Table */}
        {activeTab === 'assets' && (<div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24 }}>
            <h3 style={{ fontSize: 16, fontWeight: 700, color: '#000000', margin: '0 0 16px' }}>
              Enterprise Asset Registry Ledger
            </h3>

            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: 13 }}>
                <thead>
                  <tr style={{ borderBottom: '2px solid #000000', color: '#767676', textTransform: 'uppercase', fontSize: 11, letterSpacing: '0.05em' }}>
                    <th style={{ padding: '12px' }}>Asset Tag</th>
                    <th style={{ padding: '12px' }}>Name</th>
                    <th style={{ padding: '12px' }}>Category</th>
                    <th style={{ padding: '12px' }}>Status</th>
                    <th style={{ padding: '12px' }}>Assigned To</th>
                    <th style={{ padding: '12px' }}>Vendor</th>
                    <th style={{ padding: '12px' }}>Cost</th>
                    {canUpdateInventory && <th style={{ padding: '12px', textAlign: 'right' }}>Actions</th>}
                  </tr>
                </thead>
                <tbody>
                  {filteredAssets.map((asset, i) => {
                const st = (asset.status || '').toUpperCase();
                return (<tr key={asset.id || i} style={{ borderBottom: '1px solid #E6E6E6' }}>
                        <td style={{ padding: '14px 12px', fontWeight: 700, color: '#000000' }}>
                          {asset.asset_tag || asset.asset_code || `AST-${asset.id || i + 1001}`}
                        </td>
                        <td style={{ padding: '14px 12px', fontWeight: 600 }}>
                          <div>{asset.name}</div>
                          {(asset.brand || asset.model) && (<div style={{ fontSize: 11, color: '#767676' }}>{[asset.brand, asset.model].filter(Boolean).join(' · ')}</div>)}
                        </td>
                        <td style={{ padding: '14px 12px', color: '#555' }}>{asset.category_name || asset.category || 'Equipment'}</td>
                        <td style={{ padding: '14px 12px' }}>{renderStatusBadge(asset.status)}</td>
                        <td style={{ padding: '14px 12px', color: '#000000', fontWeight: 500 }}>
                          {asset.assigned_to_name || (st === 'ASSIGNED' ? 'Assigned' : 'Unassigned')}
                        </td>
                        <td style={{ padding: '14px 12px', color: '#555' }}>{asset.vendor_name || '—'}</td>
                        <td style={{ padding: '14px 12px', color: '#555' }}>{asset.purchase_cost ? `₹${Number(asset.purchase_cost).toLocaleString()}` : '—'}</td>
                        {canUpdateInventory && (<td style={{ padding: '14px 12px', textAlign: 'right' }}>
                            <div style={{ display: 'inline-flex', gap: 6, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                              {st === 'AVAILABLE' && (<button onClick={() => setAssignTarget(asset)} style={{ padding: '5px 10px', background: '#000', color: '#fff', border: 'none', fontSize: 11, fontWeight: 700, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                  <UserCheck size={12}/> Assign
                                </button>)}
                              {st === 'ASSIGNED' && (<button onClick={() => setReturnTarget(asset)} style={{ padding: '5px 10px', background: '#fff', color: '#000', border: '1px solid #000', fontSize: 11, fontWeight: 700, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                  <RotateCcw size={12}/> Return
                                </button>)}
                              {(st === 'AVAILABLE' || st === 'ASSIGNED') && (<button onClick={() => setMaintTarget(asset)} style={{ padding: '5px 10px', background: '#FEF7E0', color: '#B06000', border: '1px solid #F6E0A3', fontSize: 11, fontWeight: 700, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                  <Wrench size={12}/> Maintain
                                </button>)}
                              {st === 'AVAILABLE' && (<button onClick={() => handleRetire(asset)} style={{ padding: '5px 10px', background: '#F1F3F4', color: '#3C4043', border: '1px solid #DADCE0', fontSize: 11, fontWeight: 700, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                  <Archive size={12}/> Retire
                                </button>)}
                            </div>
                          </td>)}
                      </tr>);
            })}
                  {loading ? (<tr>
                      <td colSpan={canUpdateInventory ? 8 : 7} style={{ padding: '24px 12px', textAlign: 'center', color: '#767676' }}>
                        Loading asset inventory...
                      </td>
                    </tr>) : filteredAssets.length === 0 && (<tr>
                      <td colSpan={canUpdateInventory ? 8 : 7} style={{ padding: '32px 12px', textAlign: 'center', color: '#767676' }}>
                        No enterprise hardware or software assets match the current filter.
                      </td>
                    </tr>)}
                </tbody>
              </table>
            </div>
          </div>)}

        {/* Maintenance Tab */}
        {activeTab === 'maintenance' && (<div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24 }}>
            <h3 style={{ fontSize: 16, fontWeight: 700, color: '#000000', margin: '0 0 16px' }}>
              Asset Maintenance & Service Logs
            </h3>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: 13 }}>
                <thead>
                  <tr style={{ borderBottom: '2px solid #000000', color: '#767676', textTransform: 'uppercase', fontSize: 11, letterSpacing: '0.05em' }}>
                    <th style={{ padding: '12px' }}>Asset</th>
                    <th style={{ padding: '12px' }}>Type</th>
                    <th style={{ padding: '12px' }}>Description</th>
                    <th style={{ padding: '12px' }}>Vendor</th>
                    <th style={{ padding: '12px' }}>Scheduled</th>
                    <th style={{ padding: '12px' }}>Cost</th>
                    <th style={{ padding: '12px' }}>Status</th>
                    {canUpdateInventory && <th style={{ padding: '12px', textAlign: 'right' }}>Action</th>}
                  </tr>
                </thead>
                <tbody>
                  {maintenanceList.map((m) => (<tr key={m.id} style={{ borderBottom: '1px solid #E6E6E6' }}>
                      <td style={{ padding: '12px', fontWeight: 700 }}>{m.asset_tag_snapshot || m.asset_name}</td>
                      <td style={{ padding: '12px' }}>{m.maintenance_type}</td>
                      <td style={{ padding: '12px', color: '#555' }}>{m.description}</td>
                      <td style={{ padding: '12px', color: '#555' }}>{m.vendor_name || '—'}</td>
                      <td style={{ padding: '12px', color: '#555' }}>{m.scheduled_date}</td>
                      <td style={{ padding: '12px' }}>{m.cost ? `₹${Number(m.cost).toLocaleString()}` : '—'}</td>
                      <td style={{ padding: '12px' }}>{renderStatusBadge(m.status)}</td>
                      {canUpdateInventory && (<td style={{ padding: '12px', textAlign: 'right' }}>
                          {m.status !== 'Completed' && m.status !== 'Cancelled' && (<button onClick={() => handleCompleteMaintenance(m.id)} style={{ padding: '5px 10px', background: '#137333', color: '#fff', border: 'none', fontSize: 11, fontWeight: 700, cursor: 'pointer' }}>
                              Mark Complete
                            </button>)}
                        </td>)}
                    </tr>))}
                  {maintenanceList.length === 0 && (<tr>
                      <td colSpan={canUpdateInventory ? 8 : 7} style={{ padding: 28, textAlign: 'center', color: '#767676' }}>
                        No maintenance jobs logged yet.
                      </td>
                    </tr>)}
                </tbody>
              </table>
            </div>
          </div>)}

        {/* MODAL: ADD ASSET */}
        {addAssetOpen && (<div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', zIndex: 120, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
            <div style={{ background: '#ffffff', width: '100%', maxWidth: 560, padding: 28, border: '1px solid #000', maxHeight: '90vh', overflowY: 'auto' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 18 }}>
                <h3 style={{ margin: 0, fontSize: 18, fontWeight: 700 }}>Add Inventory Item</h3>
                <button onClick={() => setAddAssetOpen(false)} style={{ background: 'none', border: 'none', cursor: 'pointer' }}><X size={20}/></button>
              </div>
              <form onSubmit={handleCreateAsset} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, marginBottom: 4 }}>Asset Tag *</label>
                    <input type="text" required placeholder="e.g. AST-LAP-010" value={assetForm.asset_tag} onChange={(e) => setAssetForm({ ...assetForm, asset_tag: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3', boxSizing: 'border-box' }}/>
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, marginBottom: 4 }}>Item Name *</label>
                    <input type="text" required placeholder="e.g. MacBook Pro 14" value={assetForm.name} onChange={(e) => setAssetForm({ ...assetForm, name: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3', boxSizing: 'border-box' }}/>
                  </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, marginBottom: 4 }}>Category *</label>
                    <select required value={assetForm.category} onChange={(e) => setAssetForm({ ...assetForm, category: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3', boxSizing: 'border-box' }}>
                      {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </select>
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, marginBottom: 4 }}>Vendor (Optional)</label>
                    <select value={assetForm.vendor} onChange={(e) => setAssetForm({ ...assetForm, vendor: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3', boxSizing: 'border-box' }}>
                      <option value="">No Vendor Selected</option>
                      {vendors.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
                    </select>
                  </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, marginBottom: 4 }}>Brand</label>
                    <input type="text" placeholder="Apple / Dell / Lenovo" value={assetForm.brand} onChange={(e) => setAssetForm({ ...assetForm, brand: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3', boxSizing: 'border-box' }}/>
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, marginBottom: 4 }}>Model</label>
                    <input type="text" placeholder="Model Number" value={assetForm.model} onChange={(e) => setAssetForm({ ...assetForm, model: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3', boxSizing: 'border-box' }}/>
                  </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 12 }}>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, marginBottom: 4 }}>Cost (₹)</label>
                    <input type="number" min="0" step="0.01" placeholder="75000" value={assetForm.purchase_cost} onChange={(e) => setAssetForm({ ...assetForm, purchase_cost: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3', boxSizing: 'border-box' }}/>
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, marginBottom: 4 }}>Condition</label>
                    <select value={assetForm.condition} onChange={(e) => setAssetForm({ ...assetForm, condition: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3', boxSizing: 'border-box' }}>
                      <option value="New">New</option>
                      <option value="Good">Good</option>
                      <option value="Fair">Fair</option>
                      <option value="Damaged">Damaged</option>
                    </select>
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, marginBottom: 4 }}>Purchase Date</label>
                    <input type="date" value={assetForm.purchase_date} onChange={(e) => setAssetForm({ ...assetForm, purchase_date: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3', boxSizing: 'border-box' }}/>
                  </div>
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: 12, fontWeight: 700, marginBottom: 4 }}>Office Location</label>
                  <input type="text" value={assetForm.location} onChange={(e) => setAssetForm({ ...assetForm, location: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3', boxSizing: 'border-box' }}/>
                </div>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 8 }}>
                  <button type="button" onClick={() => setAddAssetOpen(false)} style={{ padding: '10px 18px', background: '#fff', border: '1px solid #E6E6E6', fontWeight: 600, cursor: 'pointer' }}>Cancel</button>
                  <button type="submit" disabled={submitting} style={{ padding: '10px 22px', background: '#000', color: '#fff', border: 'none', fontWeight: 700, cursor: 'pointer' }}>
                    {submitting ? 'Saving...' : 'Create Asset'}
                  </button>
                </div>
              </form>
            </div>
          </div>)}

        {/* MODAL: ADD CATEGORY */}
        {addCatOpen && (<div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', zIndex: 120, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
            <div style={{ background: '#ffffff', width: '100%', maxWidth: 420, padding: 24, border: '1px solid #000' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>New Asset Category</h3>
                <button onClick={() => setAddCatOpen(false)} style={{ background: 'none', border: 'none', cursor: 'pointer' }}><X size={18}/></button>
              </div>
              <form onSubmit={handleCreateCategory} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <input type="text" required placeholder="Category Name (e.g. Networking)" value={catForm.name} onChange={(e) => setCatForm({ ...catForm, name: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}/>
                <input type="text" placeholder="Description" value={catForm.description} onChange={(e) => setCatForm({ ...catForm, description: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}/>
                <button type="submit" disabled={submitting} style={{ padding: '10px 18px', background: '#000', color: '#fff', border: 'none', fontWeight: 700, cursor: 'pointer' }}>Create Category</button>
              </form>
            </div>
          </div>)}

        {/* MODAL: ADD VENDOR */}
        {addVendorOpen && (<div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', zIndex: 120, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
            <div style={{ background: '#ffffff', width: '100%', maxWidth: 420, padding: 24, border: '1px solid #000' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>New Vendor</h3>
                <button onClick={() => setAddVendorOpen(false)} style={{ background: 'none', border: 'none', cursor: 'pointer' }}><X size={18}/></button>
              </div>
              <form onSubmit={handleCreateVendor} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <input type="text" required placeholder="Vendor Name (e.g. Lenovo Pro)" value={vendorForm.name} onChange={(e) => setVendorForm({ ...vendorForm, name: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}/>
                <input type="text" placeholder="Contact Person" value={vendorForm.contact_person} onChange={(e) => setVendorForm({ ...vendorForm, contact_person: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}/>
                <input type="email" placeholder="Vendor Email" value={vendorForm.email} onChange={(e) => setVendorForm({ ...vendorForm, email: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}/>
                <input type="text" placeholder="Phone" value={vendorForm.phone} onChange={(e) => setVendorForm({ ...vendorForm, phone: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}/>
                <button type="submit" disabled={submitting} style={{ padding: '10px 18px', background: '#000', color: '#fff', border: 'none', fontWeight: 700, cursor: 'pointer' }}>Save Vendor</button>
              </form>
            </div>
          </div>)}

        {/* MODAL: ASSIGN ASSET */}
        {assignTarget && (<div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', zIndex: 120, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
            <div style={{ background: '#ffffff', width: '100%', maxWidth: 440, padding: 24, border: '1px solid #000' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Assign {assignTarget.asset_tag}</h3>
                <button onClick={() => setAssignTarget(null)} style={{ background: 'none', border: 'none', cursor: 'pointer' }}><X size={18}/></button>
              </div>
              <form onSubmit={handleAssignSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div>
                  <label style={{ display: 'block', fontSize: 12, fontWeight: 700, marginBottom: 4 }}>Assign To Employee *</label>
                  {employees.length > 0 ? (<select required value={assignForm.employee} onChange={(e) => setAssignForm({ ...assignForm, employee: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}>
                      {employees.map((emp) => <option key={emp.id} value={emp.id}>{emp.employee_id} — {emp.first_name} {emp.last_name}</option>)}
                    </select>) : (<input type="number" required placeholder="Employee DB ID" value={assignForm.employee} onChange={(e) => setAssignForm({ ...assignForm, employee: e.target.value })} style={{ width: '100%', padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3', boxSizing: 'border-box' }}/>)}
                </div>
                <input type="date" value={assignForm.assigned_date} onChange={(e) => setAssignForm({ ...assignForm, assigned_date: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}/>
                <input type="text" placeholder="Remarks" value={assignForm.remarks} onChange={(e) => setAssignForm({ ...assignForm, remarks: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}/>
                <button type="submit" disabled={submitting} style={{ padding: '10px 18px', background: '#000', color: '#fff', border: 'none', fontWeight: 700, cursor: 'pointer' }}>Confirm Assignment</button>
              </form>
            </div>
          </div>)}

        {/* MODAL: RETURN ASSET */}
        {returnTarget && (<div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', zIndex: 120, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
            <div style={{ background: '#ffffff', width: '100%', maxWidth: 420, padding: 24, border: '1px solid #000' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Return {returnTarget.asset_tag}</h3>
                <button onClick={() => setReturnTarget(null)} style={{ background: 'none', border: 'none', cursor: 'pointer' }}><X size={18}/></button>
              </div>
              <form onSubmit={handleReturnSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <select value={returnForm.returned_condition} onChange={(e) => setReturnForm({ ...returnForm, returned_condition: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}>
                  <option value="Good">Good</option>
                  <option value="Fair">Fair</option>
                  <option value="Damaged">Damaged</option>
                </select>
                <input type="text" placeholder="Return remarks" value={returnForm.remarks} onChange={(e) => setReturnForm({ ...returnForm, remarks: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}/>
                <button type="submit" disabled={submitting} style={{ padding: '10px 18px', background: '#000', color: '#fff', border: 'none', fontWeight: 700, cursor: 'pointer' }}>Confirm Return</button>
              </form>
            </div>
          </div>)}

        {/* MODAL: SCHEDULE MAINTENANCE */}
        {maintTarget && (<div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', zIndex: 120, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
            <div style={{ background: '#ffffff', width: '100%', maxWidth: 440, padding: 24, border: '1px solid #000' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Schedule Maintenance — {maintTarget.asset_tag}</h3>
                <button onClick={() => setMaintTarget(null)} style={{ background: 'none', border: 'none', cursor: 'pointer' }}><X size={18}/></button>
              </div>
              <form onSubmit={handleMaintSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <select value={maintForm.maintenance_type} onChange={(e) => setMaintForm({ ...maintForm, maintenance_type: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}>
                  <option value="Repair">Repair</option>
                  <option value="Preventive">Preventive</option>
                  <option value="Upgrade">Upgrade</option>
                  <option value="Inspection">Inspection</option>
                </select>
                <textarea required rows={3} placeholder="Issue or maintenance details..." value={maintForm.description} onChange={(e) => setMaintForm({ ...maintForm, description: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}/>
                <input type="number" min="0" step="0.01" placeholder="Estimated Cost (₹)" value={maintForm.cost} onChange={(e) => setMaintForm({ ...maintForm, cost: e.target.value })} style={{ padding: '9px 12px', border: '1px solid #E6E6E6', background: '#F7F6F3' }}/>
                <button type="submit" disabled={submitting} style={{ padding: '10px 18px', background: '#000', color: '#fff', border: 'none', fontWeight: 700, cursor: 'pointer' }}>Schedule Maintenance</button>
              </form>
            </div>
          </div>)}
      </div>);
    }

    // ─────────────────────────────────────────
    // EMPLOYEE / RESTRICTED VIEW (Only My Assigned Assets)
    // ─────────────────────────────────────────
    const displayMyAssets = assets;
    return (<div style={{ display: 'flex', flexDirection: 'column', gap: 32 }}>
      <div>
        <h1 className="heading-lg" style={{ fontSize: 28, marginBottom: 4 }}>My Assigned Hardware Assets</h1>
        <p className="body-md" style={{ color: '#767676' }}>Company devices, laptops, and hardware currently issued to your custody. Company-wide inventory access requires Admin permission.</p>
      </div>

      <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24 }}>
        <h3 style={{ fontSize: 16, fontWeight: 700, color: '#000000', margin: '0 0 16px' }}>
          Assigned Devices Ledger
        </h3>

        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: 13 }}>
            <thead>
              <tr style={{ borderBottom: '2px solid #000000', color: '#767676', textTransform: 'uppercase', fontSize: 11, letterSpacing: '0.05em' }}>
                <th style={{ padding: '10px 12px' }}>Asset Tag</th>
                <th style={{ padding: '10px 12px' }}>Asset Name</th>
                <th style={{ padding: '10px 12px' }}>Category</th>
                <th style={{ padding: '10px 12px' }}>Assigned Date</th>
                <th style={{ padding: '10px 12px' }}>Status</th>
              </tr>
            </thead>
            <tbody>
              {displayMyAssets.map((asset, i) => (<tr key={asset.id || i} style={{ borderBottom: '1px solid #E6E6E6' }}>
                  <td style={{ padding: '14px 12px', fontWeight: 700, color: '#000000' }}>
                    {asset.asset_tag || asset.asset_code || `AST-${asset.id || i + 1001}`}
                  </td>
                  <td style={{ padding: '14px 12px', fontWeight: 600 }}>{asset.name}</td>
                  <td style={{ padding: '14px 12px', color: '#555' }}>{asset.category_name || asset.category || 'Hardware'}</td>
                  <td style={{ padding: '14px 12px', color: '#555' }}>{asset.assigned_date || '—'}</td>
                  <td style={{ padding: '14px 12px' }}>
                    <span style={{ padding: '3px 8px', background: '#E8F0FE', color: '#1A73E8', fontSize: 11, fontWeight: 700 }}>
                      Assigned to Me
                    </span>
                  </td>
                </tr>))}
              {displayMyAssets.length === 0 && (<tr>
                  <td colSpan={5} style={{ padding: '32px 12px', textAlign: 'center', color: '#767676' }}>
                    No hardware devices or assets currently assigned to your profile.
                  </td>
                </tr>)}
            </tbody>
          </table>
        </div>
      </div>
    </div>);
}
