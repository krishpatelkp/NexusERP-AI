import React, { useEffect, useState, useCallback } from 'react';
import { api, getLocalDateString, formatTimeDisplay } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { CheckCircle2, LogIn, LogOut } from 'lucide-react';
export default function AttendancePage() {
    const { user, hasPerm } = useAuth();
    const canViewCompanyAttendance = hasPerm('attendance.view');
    const canMarkAttendance = hasPerm('attendance.mark') || hasPerm('attendance.approve');
    // Admin Tab State
    const [activeTab, setActiveTab] = useState(() => (canViewCompanyAttendance ? 'daily' : 'clock'));
    const [selectedDate, setSelectedDate] = useState(getLocalDateString());
    const [dailyRecords, setDailyRecords] = useState([]);
    // Dashboard Stats State
    const [attDashboard, setAttDashboard] = useState({
        attendance_percentage: 0,
        present_count: 0,
        absent_count: 0,
        late_count: 0,
        on_leave_count: 0,
        not_marked_count: 0,
        total_employees: 0,
    });

    // Employee State
    const [currentTime, setCurrentTime] = useState(new Date().toLocaleTimeString());
    const [clockedIn, setClockedIn] = useState(false);
    const [clockedOut, setClockedOut] = useState(false);
    const [checkInTime, setCheckInTime] = useState(null);
    const [checkOutTime, setCheckOutTime] = useState(null);
    const [myHistory, setMyHistory] = useState([]);
    const [errorMsg, setErrorMsg] = useState(null);
    // Live timer for employee view
    useEffect(() => {
        const timer = setInterval(() => {
            setCurrentTime(new Date().toLocaleTimeString());
        }, 1000);
        return () => clearInterval(timer);
    }, []);
    // Keep activeTab valid when permissions load or change dynamically
    useEffect(() => {
        if (!canViewCompanyAttendance && activeTab !== 'clock') {
            setActiveTab('clock');
        }
    }, [canViewCompanyAttendance, activeTab]);
    // Load Admin Daily Report
    const loadDailyReport = useCallback(async (dateStr) => {
        if (!canViewCompanyAttendance) return;
        try {
            const records = await api.getDailyAttendance(dateStr);
            setDailyRecords(records);
        }
        catch {
            setDailyRecords([]);
        }
    }, [canViewCompanyAttendance]);
    // Load Dashboard Stats
    const loadDashboard = useCallback(async () => {
        if (!canViewCompanyAttendance) return;
        try {
            const dash = await api.getAttendanceDashboard();
            if (dash)
                setAttDashboard(dash);
        }
        catch {
            // Fallback
        }
    }, [canViewCompanyAttendance]);
    const formatTime = (ts) => (ts ? formatTimeDisplay(ts) : '');
    const loadEmployeeData = useCallback(() => {
        const empId = user?.employee_id;
        const empCode = user?.employee_code;
        if (!empId) return;
        const todayStr = getLocalDateString();
        api.getEmployeeAttendanceHistory(empId).then((history) => {
            const list = Array.isArray(history) ? history : history?.results || [];
            if (list && list.length > 0) {
                setMyHistory(list);
                const todayRec = list.find((r) => r.date === todayStr);
                if (todayRec) {
                    setClockedIn(!!todayRec.check_in);
                    setCheckInTime(todayRec.check_in ? formatTime(todayRec.check_in) : null);
                    setClockedOut(!!todayRec.check_out);
                    setCheckOutTime(todayRec.check_out ? formatTime(todayRec.check_out) : null);
                } else {
                    setClockedIn(false);
                    setClockedOut(false);
                }
            }
            else {
                api.getDailyAttendance(todayStr).then((records) => {
                    const rList = Array.isArray(records) ? records : records?.results || [];
                    if (rList && rList.length > 0) {
                        const myRecords = rList.filter((r) => r.employee === empId || r.employee_id === empId || (empCode && r.employee_id === empCode));
                        setMyHistory(myRecords);
                        const todayRec = myRecords.find((r) => r.date === todayStr || !r.date);
                        if (todayRec) {
                            setClockedIn(!!todayRec.check_in);
                            setCheckInTime(todayRec.check_in ? formatTime(todayRec.check_in) : null);
                            setClockedOut(!!todayRec.check_out);
                            setCheckOutTime(todayRec.check_out ? formatTime(todayRec.check_out) : null);
                        }
                    }
                }).catch(() => null);
            }
        }).catch(() => null);
    }, [user?.employee_id, user?.employee_code]);
    useEffect(() => {
        loadEmployeeData();
        if (canViewCompanyAttendance) {
            loadDailyReport(selectedDate);
            loadDashboard();
        }
    }, [canViewCompanyAttendance, selectedDate, loadDailyReport, loadDashboard, loadEmployeeData]);
    const handleDateChange = (e) => {
        const val = e.target.value;
        setSelectedDate(val);
        loadDailyReport(val);
    };
    const handleCheckIn = async () => {
        try {
            const employeeId = user?.employee_id || null;
            const result = await api.checkIn(employeeId);
            if (result) {
                setClockedIn(true);
                setCheckInTime(new Date().toLocaleTimeString());
                setErrorMsg(null);
                loadEmployeeData();
                if (canViewCompanyAttendance) {
                    loadDailyReport(selectedDate);
                    loadDashboard();
                }
            }
        }
        catch (err) {
            setErrorMsg(err.message || 'Check-in failed. Please try again.');
        }
    };
    const handleCheckOut = async () => {
        try {
            const employeeId = user?.employee_id || null;
            const result = await api.checkOut(employeeId);
            if (result) {
                setClockedOut(true);
                setCheckOutTime(new Date().toLocaleTimeString());
                setErrorMsg(null);
                loadEmployeeData();
                if (canViewCompanyAttendance) {
                    loadDailyReport(selectedDate);
                    loadDashboard();
                }
            }
        }
        catch (err) {
            setErrorMsg(err.message || 'Check-out failed. Please try again.');
        }
    };
    const renderStatusBadge = (status) => {
        const st = (status || 'PRESENT').toUpperCase();
        if (st === 'PRESENT') {
            return (<span style={{ padding: '3px 8px', background: '#E6F4EA', color: '#137333', fontSize: 11, fontWeight: 700 }}>
          Present
        </span>);
        }
        if (st === 'LATE') {
            return (<span style={{ padding: '3px 8px', background: '#FEF7E0', color: '#B06000', fontSize: 11, fontWeight: 700 }}>
          Late
        </span>);
        }
        return (<span style={{ padding: '3px 8px', background: '#FCE8E6', color: '#C5221F', fontSize: 11, fontWeight: 700 }}>
        {status || 'Absent'}
      </span>);
    };
    const totalEmp = attDashboard.total_employees ?? 0;

    // ─────────────────────────────────────────
    // COMPANY ATTENDANCE VIEW (requires attendance.view)
    // ─────────────────────────────────────────
    if (canViewCompanyAttendance) {
        return (<div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
        {/* Title */}
        <div>
          <h1 className="heading-lg" style={{ fontSize: 28, marginBottom: 4 }}>Attendance Tracker & Reports</h1>
          <p className="body-md" style={{ color: '#767676' }}>Monitor daily check-in logs, late arrivals, working hours, and overall attendance rates.</p>
        </div>

        {/* Tab Buttons */}
        <div style={{ display: 'flex', gap: 8, borderBottom: '1px solid #E6E6E6', paddingBottom: 12 }}>
          <button onClick={() => setActiveTab('daily')} style={{
                padding: '10px 20px',
                background: activeTab === 'daily' ? '#000000' : 'transparent',
                color: activeTab === 'daily' ? '#ffffff' : '#000000',
                border: activeTab === 'daily' ? 'none' : '1px solid #E6E6E6',
                fontSize: 13, fontWeight: 700, cursor: 'pointer', borderRadius: 0,
            }}>
            Tab 1 — Daily Report
          </button>
          <button onClick={() => setActiveTab('dashboard')} style={{
                padding: '10px 20px',
                background: activeTab === 'dashboard' ? '#000000' : 'transparent',
                color: activeTab === 'dashboard' ? '#ffffff' : '#000000',
                border: activeTab === 'dashboard' ? 'none' : '1px solid #E6E6E6',
                fontSize: 13, fontWeight: 700, cursor: 'pointer', borderRadius: 0,
            }}>
            Tab 2 — Dashboard Analytics
          </button>
          {canMarkAttendance && (
          <button onClick={() => setActiveTab('clock')} style={{
                padding: '10px 20px',
                background: activeTab === 'clock' ? '#000000' : 'transparent',
                color: activeTab === 'clock' ? '#ffffff' : '#000000',
                border: activeTab === 'clock' ? 'none' : '1px solid #E6E6E6',
                fontSize: 13, fontWeight: 700, cursor: 'pointer', borderRadius: 0,
            }}>
            Tab 3 — Mark My Attendance
          </button>
          )}
        </div>

        {/* TAB 1: DAILY REPORT */}
        {activeTab === 'daily' && (<div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            <div style={{
                    background: '#ffffff', border: '1px solid #E6E6E6', padding: 20,
                    display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16,
                }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <span style={{ fontSize: 13, fontWeight: 700, color: '#000' }}>Select Date:</span>
                <input type="date" value={selectedDate} onChange={handleDateChange} style={{ padding: '8px 14px', background: '#F7F6F3', border: '1px solid #E6E6E6', fontSize: 14, outline: 'none' }}/>
              </div>
              <div style={{ fontSize: 13, color: '#767676', fontWeight: 500 }}>
                Showing attendance entries logged for {selectedDate}
              </div>
            </div>

            <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24 }}>
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: 13 }}>
                  <thead>
                    <tr style={{ borderBottom: '2px solid #000000', color: '#767676', textTransform: 'uppercase', fontSize: 11, letterSpacing: '0.05em' }}>
                      <th style={{ padding: '12px' }}>Employee ID</th>
                      <th style={{ padding: '12px' }}>Name</th>
                      <th style={{ padding: '12px' }}>Department</th>
                      <th style={{ padding: '12px' }}>Check In</th>
                      <th style={{ padding: '12px' }}>Check Out</th>
                      <th style={{ padding: '12px' }}>Working Hours</th>
                      <th style={{ padding: '12px' }}>Late Minutes</th>
                      <th style={{ padding: '12px' }}>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dailyRecords.map((r, i) => {
                    const mins = r.working_minutes ?? 0;
                    const hrs = (mins / 60).toFixed(1);
                    return (<tr key={r.id || i} style={{ borderBottom: '1px solid #E6E6E6' }}>
                          <td style={{ padding: '14px 12px', fontWeight: 600 }}>{r.employee_id || `EMP-${r.employee || i + 101}`}</td>
                          <td style={{ padding: '14px 12px', fontWeight: 700, color: '#000000' }}>
                            {r.employee_name || `Employee #${r.employee}`}
                          </td>
                          <td style={{ padding: '14px 12px', color: '#555' }}>{r.department || r.department_name || '—'}</td>
                          <td style={{ padding: '14px 12px', color: '#137333', fontWeight: 600 }}>{formatTimeDisplay(r.check_in)}</td>
                          <td style={{ padding: '14px 12px', color: '#555' }}>{formatTimeDisplay(r.check_out)}</td>
                          <td style={{ padding: '14px 12px', fontWeight: 600 }}>{hrs} hrs</td>
                          <td style={{ padding: '14px 12px', color: r.late_minutes > 0 ? '#C5221F' : '#555' }}>
                            {r.late_minutes ? `${r.late_minutes} mins` : '0 mins'}
                          </td>
                          <td style={{ padding: '14px 12px' }}>
                            {renderStatusBadge(r.status || 'PRESENT')}
                          </td>
                        </tr>);
                })}
                    {dailyRecords.length === 0 && (<tr>
                        <td colSpan={8} style={{ padding: 40, textAlign: 'center', color: '#767676' }}>
                          No attendance records found for {selectedDate}.
                        </td>
                      </tr>)}
                  </tbody>
                </table>
              </div>
            </div>
          </div>)}

        {/* TAB 2: DASHBOARD ANALYTICS */}
        {activeTab === 'dashboard' && (<div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
            {/* KPI Cards Grid */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 20 }}>
              <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24, borderRadius: 0 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: '#767676', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
                  Attendance Percentage
                </div>
                <div style={{ fontSize: 32, fontWeight: 700, color: '#000000', lineHeight: 1, marginBottom: 8 }}>
                  {attDashboard.attendance_percentage != null ? `${attDashboard.attendance_percentage}%` : '0%'}
                </div>
                <div style={{ fontSize: 13, color: '#137333', fontWeight: 600 }}>Target 95.0%</div>
              </div>

              <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24, borderRadius: 0 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: '#767676', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
                  Present Count
                </div>
                <div style={{ fontSize: 32, fontWeight: 700, color: '#000000', lineHeight: 1, marginBottom: 8 }}>
                  {attDashboard.present_count ?? 0}
                </div>
                <div style={{ fontSize: 13, color: '#767676' }}>out of {totalEmp} personnel</div>
              </div>

              <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24, borderRadius: 0 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: '#767676', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
                  Late Arrivals
                </div>
                <div style={{ fontSize: 32, fontWeight: 700, color: '#000000', lineHeight: 1, marginBottom: 8 }}>
                  {attDashboard.late_count ?? 0}
                </div>
                <div style={{ fontSize: 13, color: '#B06000', fontWeight: 600 }}>Flagged for Review</div>
              </div>

              <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24, borderRadius: 0 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: '#767676', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
                  Absent Count
                </div>
                <div style={{ fontSize: 32, fontWeight: 700, color: '#000000', lineHeight: 1, marginBottom: 8 }}>
                  {attDashboard.absent_count ?? 0}
                </div>
                <div style={{ fontSize: 13, color: '#C5221F', fontWeight: 600 }}>Unexcused Absences</div>
              </div>
            </div>

            {/* Attendance Vertical Breakdown */}
            <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24 }}>
              <h3 style={{ fontSize: 16, fontWeight: 700, color: '#000000', margin: '0 0 20px' }}>
                Overall Attendance Distribution Breakdown
              </h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                {[
                    { label: 'Present', count: attDashboard.present_count ?? 0 },
                    { label: 'Absent', count: attDashboard.absent_count ?? 0 },
                    { label: 'Late', count: attDashboard.late_count ?? 0 },
                    { label: 'On Leave', count: attDashboard.on_leave_count ?? 0 },
                    { label: 'Not Marked', count: attDashboard.not_marked_count ?? 0 },
                ].map((item) => {
                    const pct = totalEmp > 0 ? Math.min(100, Math.round((item.count / totalEmp) * 100)) : 0;
                    return (<div key={item.label}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, fontWeight: 600, marginBottom: 6 }}>
                        <span style={{ color: '#000000' }}>{item.label}</span>
                        <span style={{ color: '#767676' }}>{item.count} ({pct}%)</span>
                      </div>
                      <div style={{ height: 6, background: '#F7F6F3', border: '1px solid #E6E6E6' }}>
                        <div style={{ height: '100%', width: `${pct}%`, background: '#000000' }}/>
                      </div>
                    </div>);
                })}
              </div>
            </div>
          </div>)}

        {/* TAB 3: MARK MY ATTENDANCE */}
        {activeTab === 'clock' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            {errorMsg && (
              <div style={{ background: '#FCE8E6', border: '1px solid #F5C2C7', color: '#C5221F', padding: '12px 16px', fontSize: 13, fontWeight: 600 }}>
                {errorMsg}
              </div>
            )}

            <div style={{ background: '#000000', color: '#ffffff', padding: 28, border: '1px solid #000000', borderRadius: 0 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 20 }}>
                <div>
                  <div style={{ fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.05em', color: '#999999', marginBottom: 4 }}>
                    Live System Time & Attendance Clock
                  </div>
                  <div style={{ fontSize: 32, fontWeight: 700, fontFamily: 'monospace', letterSpacing: '-0.02em', marginBottom: 6 }}>
                    {currentTime}
                  </div>
                  <div style={{ fontSize: 13, color: '#cccccc' }}>
                    {clockedIn && !clockedOut && `Checked in at ${checkInTime}`}
                    {clockedIn && clockedOut && `Attendance Completed — In: ${checkInTime} | Out: ${checkOutTime}`}
                    {!clockedIn && 'No attendance recorded today'}
                  </div>
                </div>

                <div>
                  {!clockedIn ? (
                    <button onClick={handleCheckIn} style={{
                      padding: '14px 28px', background: '#137333', color: '#ffffff',
                      border: 'none', fontSize: 14, fontWeight: 700, cursor: 'pointer',
                      display: 'inline-flex', alignItems: 'center', gap: 8, borderRadius: 0,
                    }}>
                      <LogIn size={18} /> Mark Check In
                    </button>
                  ) : !clockedOut ? (
                    <button onClick={handleCheckOut} style={{
                      padding: '14px 28px', background: '#C5221F', color: '#ffffff',
                      border: 'none', fontSize: 14, fontWeight: 700, cursor: 'pointer',
                      display: 'inline-flex', alignItems: 'center', gap: 8, borderRadius: 0,
                    }}>
                      <LogOut size={18} /> Mark Check Out
                    </button>
                  ) : (
                    <div style={{
                      padding: '12px 20px', background: 'rgba(255,255,255,0.1)', color: '#ffffff',
                      fontSize: 13, fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: 8,
                    }}>
                      <CheckCircle2 size={18} color="#28C840" /> Completed
                    </div>
                  )}
                </div>
              </div>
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
        <h1 className="heading-lg" style={{ fontSize: 28, marginBottom: 4 }}>My Attendance Tracker</h1>
        <p className="body-md" style={{ color: '#767676' }}>Mark your daily clock in/out and review your past 30 days attendance history.</p>
      </div>

      {errorMsg && (<div style={{ background: '#FCE8E6', border: '1px solid #F5C2C7', color: '#C5221F', padding: '12px 16px', fontSize: 13, fontWeight: 600 }}>
          {errorMsg}
        </div>)}

      {/* Check In / Check Out Live Widget */}
      {canMarkAttendance && (
      <div style={{ background: '#000000', color: '#ffffff', padding: 28, border: '1px solid #000000', borderRadius: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 20 }}>
          <div>
            <div style={{ fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.05em', color: '#999999', marginBottom: 4 }}>
              Live System Time & Attendance Clock
            </div>
            <div style={{ fontSize: 32, fontWeight: 700, fontFamily: 'monospace', letterSpacing: '-0.02em', marginBottom: 6 }}>
              {currentTime}
            </div>
            <div style={{ fontSize: 13, color: '#cccccc' }}>
              {clockedIn && !clockedOut && `Checked in at ${checkInTime}`}
              {clockedIn && clockedOut && `Attendance Completed — In: ${checkInTime} | Out: ${checkOutTime}`}
              {!clockedIn && 'No attendance recorded today'}
            </div>
          </div>

          <div>
            {!clockedIn ? (<button onClick={handleCheckIn} style={{
                padding: '14px 28px', background: '#137333', color: '#ffffff',
                border: 'none', fontSize: 14, fontWeight: 700, cursor: 'pointer',
                display: 'inline-flex', alignItems: 'center', gap: 8, borderRadius: 0,
            }}>
                <LogIn size={18}/> Mark Check In
              </button>) : !clockedOut ? (<button onClick={handleCheckOut} style={{
                padding: '14px 28px', background: '#C5221F', color: '#ffffff',
                border: 'none', fontSize: 14, fontWeight: 700, cursor: 'pointer',
                display: 'inline-flex', alignItems: 'center', gap: 8, borderRadius: 0,
            }}>
                <LogOut size={18}/> Mark Check Out
              </button>) : (<div style={{
                padding: '12px 20px', background: 'rgba(255,255,255,0.1)', color: '#ffffff',
                fontSize: 13, fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: 8,
            }}>
                <CheckCircle2 size={18} color="#28C840"/> Completed
              </div>)}
          </div>
        </div>
      </div>
      )}

      {/* 30 Days Attendance History Table */}
      <div style={{ background: '#ffffff', border: '1px solid #E6E6E6', padding: 24 }}>
        <h3 style={{ fontSize: 16, fontWeight: 700, color: '#000000', margin: '0 0 16px' }}>
          Past 30 Days Attendance Log History
        </h3>

        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: 13 }}>
            <thead>
              <tr style={{ borderBottom: '2px solid #000000', color: '#767676', textTransform: 'uppercase', fontSize: 11, letterSpacing: '0.05em' }}>
                <th style={{ padding: '10px 12px' }}>Date</th>
                <th style={{ padding: '10px 12px' }}>Check In</th>
                <th style={{ padding: '10px 12px' }}>Check Out</th>
                <th style={{ padding: '10px 12px' }}>Hours Worked</th>
                <th style={{ padding: '10px 12px' }}>Status</th>
              </tr>
            </thead>
            <tbody>
              {myHistory.map((h, i) => {
            const mins = h.working_minutes ?? 0;
            const hrs = (mins / 60).toFixed(1);
            return (<tr key={h.id || i} style={{ borderBottom: '1px solid #E6E6E6' }}>
                    <td style={{ padding: '12px 12px', fontWeight: 600 }}>{h.date || '—'}</td>
                    <td style={{ padding: '12px 12px', color: '#137333', fontWeight: 600 }}>{formatTimeDisplay(h.check_in)}</td>
                    <td style={{ padding: '12px 12px', color: '#555' }}>{formatTimeDisplay(h.check_out)}</td>
                    <td style={{ padding: '12px 12px', fontWeight: 600 }}>{hrs} hrs</td>
                    <td style={{ padding: '12px 12px' }}>
                      {renderStatusBadge(h.status || 'PRESENT')}
                    </td>
                  </tr>);
        })}
              {myHistory.length === 0 && (<tr>
                  <td colSpan={5} style={{ padding: 24, textAlign: 'center', color: '#767676' }}>
                    No attendance records logged yet.
                  </td>
                </tr>)}
            </tbody>
          </table>
        </div>
      </div>
    </div>);
}
