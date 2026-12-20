import React, { useEffect, useState } from 'react';
import { api } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { ChevronDown, ChevronUp, FileText, PlusCircle, Trash2, Lock, X } from 'lucide-react';
export default function PayrollPage() {
    const { user, isFullAdmin, authorityRank, hasPerm } = useAuth();
    const isTopAdmin = isFullAdmin || authorityRank >= 4;
    const canGeneratePayroll = hasPerm('payroll.generate');
    const canApprovePayroll = hasPerm('payroll.approve');
    const canManagePayroll = hasPerm('payroll.view') || canGeneratePayroll || canApprovePayroll;
    // State
    const [payslips, setPayslips] = useState([]);
    const [cycles, setCycles] = useState([]);
    const [runs, setRuns] = useState([]);
    const [runPayslips, setRunPayslips] = useState([]);
    const [summary, setSummary] = useState({ total_payslips: 0, total_gross: 0, total_net: 0 });
    const [selectedRun, setSelectedRun] = useState(null);
    const [expandedPayslipId, setExpandedPayslipId] = useState(null);
    const [actionMsg, setActionMsg] = useState(null);
    const [actionErr, setActionErr] = useState(null);
    const [busy, setBusy] = useState(false);
    // Audited Payslip Adjustment Modal State (only for Processed runs)
    const [adjustSlip, setAdjustSlip] = useState(null);
    const [adjForm, setAdjForm] = useState({
        adjustment_type: 'Earning',
        title: '',
        amount: '',
        reason: '',
    });
    const [adjErr, setAdjErr] = useState(null);

    const loadPayrollData = async () => {
        try {
            const [slips, paySum] = await Promise.all([
                api.getPayslips().catch(() => []),
                canManagePayroll ? api.getPayrollSummary().catch(() => null) : Promise.resolve(null),
            ]);
            if (slips)
                setPayslips(slips);
            if (paySum) {
                setSummary({
                    total_payslips: paySum.total_payslips ?? slips.length ?? 0,
                    total_gross: paySum.total_gross ?? 0,
                    total_net: paySum.total_net_payroll ?? paySum.total_net ?? 0,
                });
            }
            if (canManagePayroll) {
                const cycList = await api.getPayrollCycles().catch(() => []);
                setCycles(cycList);
                if (cycList.length > 0) {
                    const allRuns = await Promise.all(cycList.slice(0, 5).map((c) => api.getPayrollRuns(c.id).catch(() => [])));
                    setRuns(allRuns.flat());
                } else {
                    setRuns([]);
                }
            }
        }
        catch {
            // Fallback
        }
    };

    useEffect(() => {
        loadPayrollData();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [canManagePayroll]);

    const handleCreateAndActivateCycle = async () => {
        setBusy(true);
        setActionErr(null);
        setActionMsg(null);
        try {
            const now = new Date();
            const month = now.getMonth() + 1;
            const year = now.getFullYear();
            const start = `${year}-${String(month).padStart(2, '0')}-01`;
            const endDay = new Date(year, month, 0).getDate();
            const end = `${year}-${String(month).padStart(2, '0')}-${String(endDay).padStart(2, '0')}`;
            const res = await api.createPayrollCycle({
                month,
                year,
                start_date: start,
                end_date: end,
                total_working_days: endDay,
            });
            const cycleId = res?.cycle?.id;
            if (cycleId) {
                await api.activatePayrollCycle(cycleId);
            }
            setActionMsg('Payroll cycle created and activated.');
            await loadPayrollData();
        } catch (err) {
            setActionErr(err.message || 'Failed to create payroll cycle.');
        } finally {
            setBusy(false);
        }
    };

    const handleRunWorkflow = async (cycleId, action, runId = null) => {
        setBusy(true);
        setActionErr(null);
        setActionMsg(null);
        try {
            if (action === 'create_process') {
                const created = await api.createPayrollRun(cycleId, 'Monthly payroll run');
                const newRunId = created?.payroll_run?.id;
                if (newRunId) {
                    await api.processPayrollRun(newRunId);
                }
                setActionMsg('Payroll run created and processed.');
            } else if (action === 'approve' && runId) {
                const res = await api.approvePayrollRun(runId);
                if (selectedRun && selectedRun.id === runId && res?.payroll_run) {
                    setSelectedRun(res.payroll_run);
                }
                setActionMsg('Payroll run approved.');
            } else if (action === 'finalize' && runId) {
                const res = await api.finalizePayrollRun(runId);
                if (selectedRun && selectedRun.id === runId && res?.payroll_run) {
                    setSelectedRun(res.payroll_run);
                    const slips = await api.getRunPayslips(runId).catch(() => null);
                    if (slips) setRunPayslips(slips);
                }
                setActionMsg('Payroll run finalized and payslips issued.');
            }
            await loadPayrollData();
        } catch (err) {
            setActionErr(err.message || 'Payroll action failed.');
        } finally {
            setBusy(false);
        }
    };

    const handleInspectRun = async (run) => {
        setSelectedRun(run);
        try {
            const list = await api.getRunPayslips(run.id);
            setRunPayslips(list);
        } catch {
            setRunPayslips([]);
        }
    };

    const openAdjustModal = (slip) => {
        setAdjustSlip(slip);
        setAdjForm({
            adjustment_type: 'Earning',
            title: '',
            amount: '',
            reason: '',
        });
        setAdjErr(null);
    };

    const handleSubmitAdjustment = async (e) => {
        e.preventDefault();
        if (!adjustSlip) return;
        const amt = Number(adjForm.amount);
        if (!adjForm.title.trim() || !adjForm.reason.trim() || !amt || amt <= 0) {
            setAdjErr('Please enter a valid title, positive amount, and audit reason.');
            return;
        }
        setBusy(true);
        setAdjErr(null);
        setActionErr(null);
        try {
            const res = await api.adjustPayslip(adjustSlip.id, {
                adjustment_type: adjForm.adjustment_type,
                title: adjForm.title.trim(),
                amount: amt,
                reason: adjForm.reason.trim(),
            });
            if (res?.payslip) {
                setRunPayslips((prev) => prev.map((p) => (p.id === res.payslip.id ? res.payslip : p)));
            }
            if (res?.payroll_run) {
                setSelectedRun(res.payroll_run);
            }
            setActionMsg('Audited payslip adjustment applied.');
            setAdjustSlip(null);
            await loadPayrollData();
        } catch (err) {
            setAdjErr(err.message || 'Adjustment failed.');
        } finally {
            setBusy(false);
        }
    };

    const handleRemoveAdjustment = async (adjustmentId) => {
        setBusy(true);
        setActionErr(null);
        try {
            const res = await api.deletePayrollAdjustment(adjustmentId);
            if (res?.payslip) {
                setRunPayslips((prev) => prev.map((p) => (p.id === res.payslip.id ? res.payslip : p)));
            }
            if (res?.payroll_run) {
                setSelectedRun(res.payroll_run);
            }
            setActionMsg('Payslip adjustment removed.');
            await loadPayrollData();
        } catch (err) {
            setActionErr(err.message || 'Failed to remove adjustment.');
        } finally {
            setBusy(false);
        }
    };

    const toggleExpand = (id) => {
        setExpandedPayslipId(expandedPayslipId === id ? null : id);
    };

    // ─────────────────────────────────────────
    // ADMIN / HR / PAYROLL VIEW
    // ─────────────────────────────────────────
    if (canManagePayroll) {
        const activeCycle = cycles.find((c) => (c.status || '').toLowerCase() === 'active') || cycles[0];
        return (<div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16 }}>
          <div>
            <h1 className="heading-lg" style={{ fontSize: 28, marginBottom: 4 }}>Payroll Management & Disbursement</h1>
            <p className="body-md" style={{ color: '#767676' }}>Execute monthly salary runs, audit gross/net disbursements, and inspect employee payslips.</p>
          </div>
          {canGeneratePayroll && (
            <div style={{ display: 'flex', gap: 10 }}>
              <button onClick={handleCreateAndActivateCycle} disabled={busy} style={{ padding: '10px 16px', background: '#fff', color: '#000', border: '1px solid #000', fontSize: 13, fontWeight: 700, cursor: busy ? 'not-allowed' : 'pointer' }}>
                + New Month Cycle
              </button>
              {activeCycle && (
                <button onClick={() => handleRunWorkflow(activeCycle.id, 'create_process')} disabled={busy} style={{ padding: '10px 16px', background: '#000', color: '#fff', border: 'none', fontSize: 13, fontWeight: 700, cursor: busy ? 'not-allowed' : 'pointer' }}>
                  Run & Process Payroll
                </button>
              )}
            </div>
          )}
        </div>

        {actionMsg && (<div style={{ padding: '12px 16px', background: '#E6F4EA', border: '1px solid #CEEAD6', color: '#137333', fontSize: 13, fontWeight: 600 }}>{actionMsg}</div>)}
        {actionErr && (<div style={{ padding: '12px 16px', background: '#FFF0F0', border: '1px solid #FFD0D0', color: '#D00000', fontSize: 13, fontWeight: 600 }}>{actionErr}</div>)}

        {/* Section 1 — Summary Cards (3 cards) */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 20 }}>
          <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24, borderRadius: 0 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: '#767676', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
              Total Payslips Generated
            </div>
            <div style={{ fontSize: 32, fontWeight: 700, color: '#000000', lineHeight: 1, marginBottom: 8 }}>
              {summary.total_payslips}
            </div>
            <div style={{ fontSize: 13, color: summary.total_payslips > 0 ? '#137333' : '#767676', fontWeight: 600 }}>Active Payroll Register</div>
          </div>

          <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24, borderRadius: 0 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: '#767676', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
              Total Gross Payroll
            </div>
            <div style={{ fontSize: 32, fontWeight: 700, color: '#000000', lineHeight: 1, marginBottom: 8 }}>
              ₹{Number(summary.total_gross || 0).toLocaleString()}
            </div>
            <div style={{ fontSize: 13, color: '#767676' }}>Pre-tax Compensation</div>
          </div>

          <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24, borderRadius: 0 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: '#767676', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
              Total Net Payroll Outflow
            </div>
            <div style={{ fontSize: 32, fontWeight: 700, color: '#000000', lineHeight: 1, marginBottom: 8 }}>
              ₹{Number(summary.total_net || 0).toLocaleString()}
            </div>
            <div style={{ fontSize: 13, color: summary.total_net > 0 ? '#137333' : '#767676', fontWeight: 600 }}>Disbursed to Accounts</div>
          </div>
        </div>

        {/* Table of Payroll Runs */}
        <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24 }}>
          <h3 style={{ fontSize: 16, fontWeight: 700, color: '#000000', margin: '0 0 16px' }}>
            Monthly Payroll Execution Runs
          </h3>

          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: 13 }}>
              <thead>
                <tr style={{ borderBottom: '2px solid #000000', color: '#767676', textTransform: 'uppercase', fontSize: 11, letterSpacing: '0.05em' }}>
                  <th style={{ padding: '12px' }}>Month</th>
                  <th style={{ padding: '12px' }}>Year</th>
                  <th style={{ padding: '12px' }}>Status</th>
                  <th style={{ padding: '12px' }}>Total Employees</th>
                  <th style={{ padding: '12px' }}>Total Net Disbursed</th>
                  <th style={{ padding: '12px', textAlign: 'right' }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (<tr key={run.id} style={{ borderBottom: '1px solid #E6E6E6' }}>
                    <td style={{ padding: '14px 12px', fontWeight: 700, color: '#000000' }}>{run.cycle_period || `Run #${run.run_number || run.id}`}</td>
                    <td style={{ padding: '14px 12px', color: '#555' }}>{run.created_at?.split('T')[0] || new Date().getFullYear()}</td>
                    <td style={{ padding: '14px 12px' }}>
                      <span style={{ padding: '3px 8px', background: '#E6F4EA', color: '#137333', fontSize: 11, fontWeight: 700 }}>
                        {run.status}
                      </span>
                    </td>
                    <td style={{ padding: '14px 12px', fontWeight: 600 }}>{run.total_employees} Employees</td>
                    <td style={{ padding: '14px 12px', fontWeight: 700, color: '#000000' }}>₹{Number(run.total_net || 0).toLocaleString()}</td>
                    <td style={{ padding: '14px 12px', textAlign: 'right', display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                      {canApprovePayroll && (run.status || '').toLowerCase() === 'processed' && (
                        <button onClick={() => handleRunWorkflow(run.cycle, 'approve', run.id)} disabled={busy} style={{ padding: '6px 12px', background: '#1A73E8', color: '#fff', border: 'none', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
                          Approve
                        </button>
                      )}
                      {canApprovePayroll && (run.status || '').toLowerCase() === 'approved' && (
                        <button onClick={() => handleRunWorkflow(run.cycle, 'finalize', run.id)} disabled={busy} style={{ padding: '6px 12px', background: '#137333', color: '#fff', border: 'none', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
                          Finalize
                        </button>
                      )}
                      <button onClick={() => handleInspectRun(run)} style={{
                    padding: '6px 12px', background: '#000000', color: '#ffffff',
                    border: 'none', fontSize: 12, fontWeight: 600, cursor: 'pointer', borderRadius: 0,
                }}>
                        Inspect Run
                      </button>
                    </td>
                  </tr>))}
                {runs.length === 0 && (
                  <tr>
                    <td colSpan={6} style={{ padding: '32px 12px', textAlign: 'center', color: '#767676' }}>
                      No payroll execution runs recorded yet for this workspace.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Selected Run Inspection Panel */}
        {selectedRun && (<div style={{ background: '#ffffff', border: '1px solid #000000', padding: 24 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
              <div>
                <h3 style={{ fontSize: 18, fontWeight: 700, color: '#000000', margin: 0 }}>
                  Payslips Ledger for Run #{selectedRun.run_number || selectedRun.id}
                </h3>
                <p style={{ fontSize: 13, color: '#767676', margin: '4px 0 0' }}>
                  {selectedRun.total_employees} employee payslips generated • ₹{Number(selectedRun.total_net || 0).toLocaleString()} net disbursed
                </p>
              </div>
              <button onClick={() => setSelectedRun(null)} style={{ padding: '6px 12px', background: '#F7F6F3', border: '1px solid #E6E6E6', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
                Close Inspection
              </button>
            </div>

            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: 13 }}>
                <thead>
                  <tr style={{ borderBottom: '2px solid #000000', color: '#767676', textTransform: 'uppercase', fontSize: 11 }}>
                    <th style={{ padding: '10px' }}>Employee</th>
                    <th style={{ padding: '10px' }}>Basic Salary</th>
                    <th style={{ padding: '10px' }}>Gross Salary</th>
                    <th style={{ padding: '10px' }}>Deductions</th>
                    <th style={{ padding: '10px' }}>Net Salary</th>
                    <th style={{ padding: '10px' }}>LOP / Adjustments</th>
                    <th style={{ padding: '10px' }}>Status</th>
                    <th style={{ padding: '10px', textAlign: 'right' }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {runPayslips.length > 0 ? (
                    runPayslips.map((slip, i) => {
                      const isProcessed = (selectedRun.status || '').toLowerCase() === 'processed';
                      const adjs = Array.isArray(slip.adjustments) ? slip.adjustments : [];
                      const lopDays = Number(slip.loss_of_pay_days || 0);
                      return (
                      <tr key={slip.id || i} style={{ borderBottom: '1px solid #E6E6E6' }}>
                        <td style={{ padding: '12px 10px', fontWeight: 600 }}>{slip.employee_name || slip.employee || 'Employee'}</td>
                        <td style={{ padding: '12px 10px' }}>₹{Number(slip.basic_salary || 0).toLocaleString()}</td>
                        <td style={{ padding: '12px 10px' }}>₹{Number(slip.gross_salary || 0).toLocaleString()}</td>
                        <td style={{ padding: '12px 10px', color: '#C5221F' }}>₹{Number(slip.total_deductions ?? slip.deductions ?? 0).toLocaleString()}</td>
                        <td style={{ padding: '12px 10px', fontWeight: 700 }}>₹{Number(slip.net_salary || 0).toLocaleString()}</td>
                        <td style={{ padding: '12px 10px', fontSize: 12 }}>
                          {lopDays > 0 && (
                            <div style={{ color: '#B06000', fontWeight: 600, marginBottom: adjs.length > 0 ? 4 : 0 }}>
                              LOP: {lopDays} day{lopDays === 1 ? '' : 's'}
                            </div>
                          )}
                          {adjs.length > 0 ? (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                              {adjs.map((adj) => (
                                <div key={adj.id} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '2px 6px', background: adj.adjustment_type === 'Earning' ? '#E6F4EA' : '#FCE8E6', color: adj.adjustment_type === 'Earning' ? '#137333' : '#C5221F', fontWeight: 600 }} title={`${adj.reason} (by ${adj.created_by_name || 'admin'})`}>
                                  <span>{adj.adjustment_type === 'Earning' ? '+' : '-'}₹{Number(adj.amount).toLocaleString()} {adj.title}</span>
                                  {isProcessed && canGeneratePayroll && (isTopAdmin || (slip.employee_user_id !== user?.id && (slip.employee_authority_rank || 1) < authorityRank)) && (
                                    <button type="button" onClick={() => handleRemoveAdjustment(adj.id)} disabled={busy} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0, color: 'inherit', display: 'inline-flex' }} title="Remove adjustment">
                                      <Trash2 size={12}/>
                                    </button>
                                  )}
                                </div>
                              ))}
                            </div>
                          ) : (
                            lopDays === 0 && <span style={{ color: '#999' }}>None</span>
                          )}
                        </td>
                        <td style={{ padding: '12px 10px' }}>
                          <span style={{ padding: '2px 6px', background: '#E6F4EA', color: '#137333', fontSize: 11, fontWeight: 700 }}>{slip.status || 'PAID'}</span>
                        </td>
                        <td style={{ padding: '12px 10px', textAlign: 'right' }}>
                          {isProcessed && canGeneratePayroll ? (
                            (isTopAdmin || (slip.employee_user_id !== user?.id && (slip.employee_authority_rank || 1) < authorityRank)) ? (
                              <button type="button" onClick={() => openAdjustModal(slip)} disabled={busy} style={{
                                padding: '5px 10px', background: '#fff', color: '#000', border: '1px solid #000',
                                fontSize: 11, fontWeight: 700, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4,
                              }}>
                                <PlusCircle size={12}/> Adjust Pay
                              </button>
                            ) : (
                              <span style={{ fontSize: 11, color: '#767676', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                <Lock size={11}/> Protected
                              </span>
                            )
                          ) : (
                            <span style={{ fontSize: 11, color: '#767676', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                              <Lock size={11}/> {isProcessed ? 'View Only' : 'Locked'}
                            </span>
                          )}
                        </td>
                      </tr>);
                    })
                  ) : (
                    <tr>
                      <td colSpan={8} style={{ padding: '24px 10px', textAlign: 'center', color: '#767676' }}>
                        No individual employee payslip line items found for this cycle.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>)}

          {/* Audited Payslip Adjustment Modal */}
          {adjustSlip && (
            <div style={{
              position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
              background: 'rgba(0,0,0,0.55)', zIndex: 1100,
              display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 20,
            }}>
              <div style={{ background: '#ffffff', width: '100%', maxWidth: 460, padding: 28, border: '1px solid #000000' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
                  <div>
                    <div style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', color: '#767676' }}>
                      Processed Run Adjustment
                    </div>
                    <h3 style={{ fontSize: 18, fontWeight: 700, margin: '4px 0 0', color: '#000' }}>
                      Adjust Pay — {adjustSlip.employee_name}
                    </h3>
                  </div>
                  <button type="button" onClick={() => setAdjustSlip(null)} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#767676' }}>
                    <X size={20}/>
                  </button>
                </div>

                {adjErr && (
                  <div style={{ padding: '10px 12px', background: '#FCE8E6', border: '1px solid #FAD2CF', color: '#C5221F', fontSize: 12, fontWeight: 600, marginBottom: 14 }}>
                    {adjErr}
                  </div>
                )}

                <form onSubmit={handleSubmitAdjustment} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, textTransform: 'uppercase', marginBottom: 6 }}>
                      Adjustment Type *
                    </label>
                    <select value={adjForm.adjustment_type} onChange={(e) => setAdjForm({ ...adjForm, adjustment_type: e.target.value })} style={{ width: '100%', padding: '10px 12px', background: '#F7F6F3', border: '1px solid #E6E6E6', fontSize: 13 }}>
                      <option value="Earning">Bonus / Earning (+)</option>
                      <option value="Deduction">Manual Deduction (-)</option>
                    </select>
                  </div>

                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, textTransform: 'uppercase', marginBottom: 6 }}>
                      Label / Title *
                    </label>
                    <input type="text" required value={adjForm.title} onChange={(e) => setAdjForm({ ...adjForm, title: e.target.value })} placeholder="e.g. Performance Bonus, Salary Advance" style={{ width: '100%', padding: '10px 12px', background: '#F7F6F3', border: '1px solid #E6E6E6', fontSize: 13 }}/>
                  </div>

                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, textTransform: 'uppercase', marginBottom: 6 }}>
                      Amount (₹) *
                    </label>
                    <input type="number" min="1" step="0.01" required value={adjForm.amount} onChange={(e) => setAdjForm({ ...adjForm, amount: e.target.value })} placeholder="e.g. 2500" style={{ width: '100%', padding: '10px 12px', background: '#F7F6F3', border: '1px solid #E6E6E6', fontSize: 13 }}/>
                  </div>

                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, textTransform: 'uppercase', marginBottom: 6 }}>
                      Audit Reason (Required) *
                    </label>
                    <textarea rows={2} required value={adjForm.reason} onChange={(e) => setAdjForm({ ...adjForm, reason: e.target.value })} placeholder="Explain why this adjustment is being recorded for audit..." style={{ width: '100%', padding: '10px 12px', background: '#F7F6F3', border: '1px solid #E6E6E6', fontSize: 13, fontFamily: 'inherit' }}/>
                  </div>

                  <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 6 }}>
                    <button type="button" onClick={() => setAdjustSlip(null)} style={{ padding: '8px 16px', background: '#F1F3F4', color: '#3C4043', border: 'none', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}>
                      Cancel
                    </button>
                    <button type="submit" disabled={busy} style={{ padding: '8px 18px', background: '#000', color: '#fff', border: 'none', fontSize: 13, fontWeight: 700, cursor: busy ? 'not-allowed' : 'pointer' }}>
                      {busy ? 'Applying...' : 'Apply Adjustment'}
                    </button>
                  </div>
                </form>
              </div>
            </div>
          )}
      </div>);
    }
    // ─────────────────────────────────────────
    // EMPLOYEE VIEW
    // ─────────────────────────────────────────
    return (<div style={{ display: 'flex', flexDirection: 'column', gap: 32 }}>
      <div>
        <h1 className="heading-lg" style={{ fontSize: 28, marginBottom: 4 }}>My Salary Payslips</h1>
        <p className="body-md" style={{ color: '#767676' }}>View monthly net payouts, tax deductions, and itemized compensation breakdowns.</p>
      </div>

      <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24 }}>
        <h3 style={{ fontSize: 16, fontWeight: 700, color: '#000000', margin: '0 0 16px' }}>
          Monthly Payslips Ledger
        </h3>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {payslips.length > 0 ? (payslips.map((slip, i) => {
            const id = slip.id || i;
            const isExpanded = expandedPayslipId === id;
            const basic = Number(slip.basic_salary || 0);
            const gross = Number(slip.gross_salary || 0);
            const net = Number(slip.net_salary || 0);
            const deductions = Number(slip.total_deductions ?? slip.deductions ?? 0);
            return (<div key={id} style={{ border: '1px solid #E6E6E6', background: '#ffffff' }}>
                  {/* Header Row */}
                  <div onClick={() => toggleExpand(id)} style={{
                    padding: '16px 20px', display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                    cursor: 'pointer', background: isExpanded ? '#fafafa' : '#ffffff',
                }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                      <div style={{
                    width: 40, height: 40, background: '#000000', color: '#ffffff',
                    display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700, fontSize: 14,
                }}>
                        <FileText size={18}/>
                      </div>
                      <div>
                        <div style={{ fontSize: 15, fontWeight: 700, color: '#000000' }}>
                          {slip.month || 'Current'} {slip.year || new Date().getFullYear()} Payslip
                        </div>
                        <div style={{ fontSize: 12, color: '#767676' }}>
                          Disbursed on {slip.disbursement_date || 'Pending'}
                        </div>
                      </div>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: 24 }}>
                      <div style={{ textAlign: 'right' }}>
                        <div style={{ fontSize: 16, fontWeight: 700, color: '#000000' }}>₹{net.toLocaleString()}</div>
                        <div style={{ fontSize: 11, color: '#137333', fontWeight: 600 }}>Net Salary Paid</div>
                      </div>
                      {isExpanded ? <ChevronUp size={18}/> : <ChevronDown size={18}/>}
                    </div>
                  </div>

                  {/* Itemized Breakdown (Collapsible) */}
                  {isExpanded && (<div style={{ padding: '20px 24px', borderTop: '1px solid #E6E6E6', background: '#F7F6F3' }}>
                      <div style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em', color: '#767676', marginBottom: 12 }}>
                        Itemized Compensation Breakdown
                      </div>
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 16, fontSize: 13 }}>
                        <div>
                          <div style={{ color: '#767676' }}>Basic Salary</div>
                          <div style={{ fontWeight: 700, color: '#000' }}>₹{basic.toLocaleString()}</div>
                        </div>
                        <div>
                          <div style={{ color: '#767676' }}>House Rent Allowance (HRA)</div>
                          <div style={{ fontWeight: 700, color: '#000' }}>₹{(basic * 0.4).toLocaleString()}</div>
                        </div>
                        <div>
                          <div style={{ color: '#767676' }}>Special Allowances</div>
                          <div style={{ fontWeight: 700, color: '#000' }}>₹{Math.max(0, gross - basic - (basic * 0.4)).toLocaleString()}</div>
                        </div>
                        <div>
                          <div style={{ color: '#767676' }}>Gross Salary</div>
                          <div style={{ fontWeight: 700, color: '#000' }}>₹{gross.toLocaleString()}</div>
                        </div>
                        <div>
                          <div style={{ color: '#767676' }}>PF, LOP & Deductions</div>
                          <div style={{ fontWeight: 700, color: '#C5221F' }}>₹{deductions.toLocaleString()}</div>
                        </div>
                        {Number(slip.loss_of_pay_days || 0) > 0 && (
                          <div>
                            <div style={{ color: '#767676' }}>Unpaid Leave (LOP)</div>
                            <div style={{ fontWeight: 700, color: '#B06000' }}>{slip.loss_of_pay_days} day(s)</div>
                          </div>
                        )}
                        <div>
                          <div style={{ color: '#767676' }}>Net Payable Amount</div>
                          <div style={{ fontWeight: 700, color: '#137333', fontSize: 15 }}>₹{net.toLocaleString()}</div>
                        </div>
                      </div>
                      {Array.isArray(slip.adjustments) && slip.adjustments.length > 0 && (
                        <div style={{ marginTop: 14, paddingTop: 12, borderTop: '1px solid #E6E6E6' }}>
                          <div style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', color: '#767676', marginBottom: 6 }}>
                            Manual Adjustments
                          </div>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                            {slip.adjustments.map((adj) => (
                              <span key={adj.id} style={{ padding: '4px 8px', fontSize: 12, fontWeight: 600, background: adj.adjustment_type === 'Earning' ? '#E6F4EA' : '#FCE8E6', color: adj.adjustment_type === 'Earning' ? '#137333' : '#C5221F' }}>
                                {adj.adjustment_type === 'Earning' ? '+' : '-'}₹{Number(adj.amount).toLocaleString()} • {adj.title} ({adj.reason})
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>)}
                </div>);
        })) : (<div style={{ border: '1px solid #E6E6E6', padding: '32px 20px', background: '#ffffff', textAlign: 'center', color: '#767676' }}>
              No salary payslips generated yet for your account.
            </div>)}
        </div>
      </div>
    </div>);
}
