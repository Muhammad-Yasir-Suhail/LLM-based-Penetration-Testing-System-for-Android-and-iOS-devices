'use client';

import React, { createContext, useContext, useState, useEffect } from 'react';
import {
  Project,
  Application,
  Finding,
  FindingStatus,
  FindingSeverity,
  AttackSurfaceNode,
  AttackSurfaceEdge,
  CorrelatedIssue,
  AnalysisRun,
  ActivityEvent,
  TeamMember,
  SecurityReport,
  SecurityEngine
} from '@/types';
import { initialProjects } from '@/data/mockProjects';
import { initialApplications } from '@/data/mockApplications';
import { initialFindings } from '@/data/mockFindings';
import { initialAttackSurfaceNodes, initialAttackSurfaceEdges } from '@/data/mockAttackSurface';
import { initialCorrelatedIssues } from '@/data/mockCorrelations';
import { initialAnalyses } from '@/data/mockAnalyses';
import { initialTeamMembers } from '@/data/mockTeam';
import { initialActivityEvents } from '@/data/mockActivity';
import { initialReports } from '@/data/mockReports';
import { initialSecurityEngines } from '@/data/mockEngines';
import { calculateSecurityScore, ScoreBreakdown } from '@/lib/scoringEngine';

interface AppStateContextType {
  projects: Project[];
  applications: Application[];
  findings: Finding[];
  attackSurfaceNodes: AttackSurfaceNode[];
  attackSurfaceEdges: AttackSurfaceEdge[];
  correlatedIssues: CorrelatedIssue[];
  analyses: AnalysisRun[];
  teamMembers: TeamMember[];
  activityEvents: ActivityEvent[];
  reports: SecurityReport[];
  engines: SecurityEngine[];
  
  // Workspace & Active selection
  activeWorkspace: string;
  setActiveWorkspace: (ws: string) => void;
  selectedAppId: string;
  setSelectedAppId: (id: string) => void;
  
  // Modals & Drawers
  searchModalOpen: boolean;
  setSearchModalOpen: (open: boolean) => void;
  notificationsOpen: boolean;
  setNotificationsOpen: (open: boolean) => void;
  demoModalOpen: boolean;
  setDemoModalOpen: (open: boolean) => void;
  onboardingOpen: boolean;
  setOnboardingOpen: (open: boolean) => void;
  
  // Actions
  resolveFinding: (findingId: string, note?: string) => void;
  updateFindingStatus: (findingId: string, status: FindingStatus) => void;
  assignFinding: (findingId: string, assigneeName: string) => void;
  addNewProject: (project: Omit<Project, 'id' | 'openFindingsCount' | 'securityScore' | 'lastScan'>) => Project;
  addNewApplication: (app: Omit<Application, 'id' | 'securityScore' | 'lastAnalyzed' | 'findingsCount' | 'versionHistory' | 'attackSurfaceScore'>) => Application;
  addReport: (report: Omit<SecurityReport, 'id' | 'reportNumber' | 'generatedDate' | 'status'>) => SecurityReport;
  inviteMember: (name: string, email: string, role: TeamMember['role']) => void;
  resetToDefaultData: () => void;
  ingestRealRun: (session: RealRunSession) => string | undefined;
  
  // Dynamic metrics
  workspaceScore: ScoreBreakdown;
  selectedApplication?: Application;
}

/** Loose shape of an AgentController analysis session (see /api/analysis/run). */
interface RealRunSession {
  sessionId?: string;
  durationSeconds?: number;
  totalActionsExecuted?: number;
  actionsRegistry?: unknown[];
  targetApk?: {
    fileName?: string;
    packageName?: string;
    versionName?: string;
    versionCode?: string | number;
    sha256?: string;
    fileSizeFormatted?: string;
    minSdkVersion?: string | number;
    targetSdkVersion?: string | number;
    totalZipEntries?: number;
  };
  summary?: { summaryNarrative?: string };
  findings?: Array<Record<string, unknown>>;
}

/** Neutral actor for system-generated activity (replaces the former seeded persona). */
const ANALYST = {
  name: 'Security Analyst',
  email: 'analyst@vulnscope.local',
  avatar: 'https://api.dicebear.com/7.x/initials/svg?seed=SA'
};

const AppStateContext = createContext<AppStateContextType | undefined>(undefined);

export const AppStateProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [projects, setProjects] = useState<Project[]>(initialProjects);
  const [applications, setApplications] = useState<Application[]>(initialApplications);
  const [findings, setFindings] = useState<Finding[]>(initialFindings);
  const [attackSurfaceNodes, setAttackSurfaceNodes] = useState<AttackSurfaceNode[]>(initialAttackSurfaceNodes);
  const [attackSurfaceEdges] = useState<AttackSurfaceEdge[]>(initialAttackSurfaceEdges);
  const [correlatedIssues, setCorrelatedIssues] = useState<CorrelatedIssue[]>(initialCorrelatedIssues);
  const [analyses, setAnalyses] = useState<AnalysisRun[]>(initialAnalyses);
  const [teamMembers, setTeamMembers] = useState<TeamMember[]>(initialTeamMembers);
  const [activityEvents, setActivityEvents] = useState<ActivityEvent[]>(initialActivityEvents);
  const [reports, setReports] = useState<SecurityReport[]>(initialReports);
  const [engines] = useState<SecurityEngine[]>(initialSecurityEngines);

  const [activeWorkspace, setActiveWorkspace] = useState<string>("VulnScope Workspace");
  const [selectedAppId, setSelectedAppId] = useState<string>("");
  const [searchModalOpen, setSearchModalOpen] = useState<boolean>(false);
  const [notificationsOpen, setNotificationsOpen] = useState<boolean>(false);
  const [demoModalOpen, setDemoModalOpen] = useState<boolean>(false);
  const [onboardingOpen, setOnboardingOpen] = useState<boolean>(false);

  // Persist real-run dashboard state so it survives reloads / navigation (in-memory otherwise).
  const PERSIST_KEY = 'vulnscope.dashboard.v1';
  const hydratedRef = React.useRef(false);

  useEffect(() => {
    try {
      const raw = typeof window !== 'undefined' ? window.localStorage.getItem(PERSIST_KEY) : null;
      if (raw) {
        const s = JSON.parse(raw);
        if (Array.isArray(s.findings)) setFindings(s.findings);
        if (Array.isArray(s.applications)) setApplications(s.applications);
        if (Array.isArray(s.projects)) setProjects(s.projects);
        if (Array.isArray(s.analyses)) setAnalyses(s.analyses);
        if (Array.isArray(s.activityEvents)) setActivityEvents(s.activityEvents);
        if (Array.isArray(s.reports)) setReports(s.reports);
        if (typeof s.selectedAppId === 'string') setSelectedAppId(s.selectedAppId);
      }
    } catch { /* ignore corrupt snapshot */ }
    hydratedRef.current = true;
  }, []);

  useEffect(() => {
    if (!hydratedRef.current || typeof window === 'undefined') return;
    // Don't clobber a saved snapshot with the empty initial state during the mount pass
    // (hydration's setState has not committed yet on the first run). resetToDefaultData
    // clears localStorage explicitly, so skipping empty writes here is safe.
    const isEmpty = !findings.length && !applications.length && !projects.length &&
      !analyses.length && !activityEvents.length && !reports.length;
    if (isEmpty) return;
    try {
      window.localStorage.setItem(PERSIST_KEY, JSON.stringify({
        findings, applications, projects, analyses, activityEvents, reports, selectedAppId
      }));
    } catch { /* quota / serialization failure is non-fatal */ }
  }, [findings, applications, projects, analyses, activityEvents, reports, selectedAppId]);

  // Dynamic Workspace Score
  const workspaceScore = calculateSecurityScore(findings);

  // Synchronize dynamic application scores whenever findings change
  useEffect(() => {
    setApplications(prevApps =>
      prevApps.map(app => {
        const appFindings = findings.filter(f => f.applicationId === app.id);
        const appScore = calculateSecurityScore(appFindings);
        
        let critical = 0, high = 0, medium = 0, low = 0, info = 0;
        appFindings.filter(f => f.status === 'Open' || f.status === 'In Review').forEach(f => {
          if (f.severity === 'Critical') critical++;
          if (f.severity === 'High') high++;
          if (f.severity === 'Medium') medium++;
          if (f.severity === 'Low') low++;
          if (f.severity === 'Info') info++;
        });

        return {
          ...app,
          securityScore: appScore.score,
          findingsCount: { critical, high, medium, low, info }
        };
      })
    );

    // Update Projects Scores
    setProjects(prevProjects =>
      prevProjects.map(proj => {
        const projFindings = findings.filter(f => f.projectId === proj.id);
        const projScore = calculateSecurityScore(projFindings);
        const openCount = projFindings.filter(f => f.status === 'Open' || f.status === 'In Review').length;
        
        let status: 'Healthy' | 'Needs Attention' | 'Critical Risk' = 'Healthy';
        if (projScore.score < 70) status = 'Critical Risk';
        else if (projScore.score < 85) status = 'Needs Attention';

        return {
          ...proj,
          securityScore: projScore.score,
          openFindingsCount: openCount,
          status
        };
      })
    );
  }, [findings]);

  // Actions
  const updateFindingStatus = (findingId: string, newStatus: FindingStatus) => {
    let targetFinding: Finding | undefined;
    
    setFindings(prev =>
      prev.map(f => {
        if (f.id === findingId) {
          targetFinding = { ...f, status: newStatus };
          return targetFinding;
        }
        return f;
      })
    );

    if (targetFinding) {
      // Add activity event
      const newEvent: ActivityEvent = {
        id: `act-${Date.now()}`,
        type: newStatus === 'Resolved' ? 'finding_resolved' : 'finding_detected',
        title: `Finding ${newStatus === 'Resolved' ? 'Resolved' : `Status Updated to ${newStatus}`}`,
        description: `${targetFinding.findingNumber} (${targetFinding.title}) marked as ${newStatus}.`,
        timestamp: 'Just now',
        user: { ...ANALYST },
        metadata: {
          applicationName: targetFinding.applicationName,
          findingTitle: targetFinding.title,
          severity: targetFinding.severity
        }
      };

      setActivityEvents(prev => [newEvent, ...prev]);

      // Update Attack Surface node risk if applicable
      setAttackSurfaceNodes(prevNodes =>
        prevNodes.map(node => {
          if (node.relatedFindingsCount > 0 && targetFinding?.affectedComponent.includes(node.name)) {
            return {
              ...node,
              risk: newStatus === 'Resolved' ? 'Safe' : node.risk,
              relatedFindingsCount: Math.max(0, node.relatedFindingsCount - 1)
            };
          }
          return node;
        })
      );
    }
  };

  const resolveFinding = (findingId: string) => {
    updateFindingStatus(findingId, 'Resolved');
  };

  const assignFinding = (findingId: string, assigneeName: string) => {
    setFindings(prev =>
      prev.map(f => (f.id === findingId ? { ...f, assignedTo: assigneeName } : f))
    );
  };

  const addNewProject = (projectData: Omit<Project, 'id' | 'openFindingsCount' | 'securityScore' | 'lastScan'>): Project => {
    const newProj: Project = {
      ...projectData,
      id: `proj-${Date.now()}`,
      openFindingsCount: 0,
      securityScore: 100,
      lastScan: 'Never',
      status: 'Healthy'
    };
    setProjects(prev => [newProj, ...prev]);
    return newProj;
  };

  const addNewApplication = (appData: Omit<Application, 'id' | 'securityScore' | 'lastAnalyzed' | 'findingsCount' | 'versionHistory' | 'attackSurfaceScore'>): Application => {
    const newApp: Application = {
      ...appData,
      id: `app-${Date.now()}`,
      securityScore: 92,
      lastAnalyzed: 'Just uploaded',
      attackSurfaceScore: 45,
      findingsCount: { critical: 0, high: 1, medium: 2, low: 1, info: 0 },
      versionHistory: [
        {
          version: appData.currentVersion,
          buildNumber: appData.currentBuild,
          scanDate: 'Just now',
          securityScore: 92,
          criticalFindings: 0,
          highFindings: 1,
          totalFindings: 4,
          fileSize: appData.fileSize,
          changesSummary: 'Initial application build uploaded to VulnScope.',
          events: [
            {
              type: 'score_change',
              label: 'Initial Analysis Baseline',
              description: 'Generated initial security posture baseline.'
            }
          ]
        }
      ]
    };
    setApplications(prev => [newApp, ...prev]);
    
    // Add activity event
    setActivityEvents(prev => [
      {
        id: `act-${Date.now()}`,
        type: 'app_uploaded',
        title: 'New Application Build Added',
        description: `${newApp.name} (${newApp.currentVersion}) registered in ${newApp.projectName}.`,
        timestamp: 'Just now',
        user: { ...ANALYST },
        metadata: {
          applicationName: newApp.name
        }
      },
      ...prev
    ]);

    return newApp;
  };

  const addReport = (reportData: Omit<SecurityReport, 'id' | 'reportNumber' | 'generatedDate' | 'status'>): SecurityReport => {
    const newRep: SecurityReport = {
      ...reportData,
      id: `rep-${Date.now()}`,
      reportNumber: `REP-2026-0${reports.length + 45}`,
      generatedDate: 'Just now',
      status: 'Ready'
    };
    setReports(prev => [newRep, ...prev]);

    setActivityEvents(prev => [
      {
        id: `act-${Date.now()}`,
        type: 'report_generated',
        title: 'Security Report Generated',
        description: `${newRep.title} generated for ${newRep.applicationName}.`,
        timestamp: 'Just now',
        user: { ...ANALYST },
        metadata: {
          applicationName: newRep.applicationName,
          reportType: newRep.type
        }
      },
      ...prev
    ]);

    return newRep;
  };

  const inviteMember = (name: string, email: string, role: TeamMember['role']) => {
    const newMember: TeamMember = {
      id: `user-${Date.now()}`,
      name,
      email,
      role,
      status: 'Invited',
      lastActive: 'Invitation Pending',
      projectsAssigned: [],
      avatar: `https://api.dicebear.com/7.x/initials/svg?seed=${encodeURIComponent(name)}`
    };
    setTeamMembers(prev => [...prev, newMember]);
  };

  const resetToDefaultData = () => {
    setProjects(initialProjects);
    setApplications(initialApplications);
    setFindings(initialFindings);
    setAttackSurfaceNodes(initialAttackSurfaceNodes);
    setCorrelatedIssues(initialCorrelatedIssues);
    setAnalyses(initialAnalyses);
    setTeamMembers(initialTeamMembers);
    setActivityEvents(initialActivityEvents);
    setReports(initialReports);
    setSelectedAppId("");
    try { if (typeof window !== 'undefined') window.localStorage.removeItem(PERSIST_KEY); } catch { /* noop */ }
  };

  // ---- Real-run ingestion: map an AgentController session into dashboard state ----
  const ingestRealRun = (session: RealRunSession): string | undefined => {
    const list = Array.isArray(session?.findings) ? session.findings : [];
    if (list.length === 0) return undefined;

    const str = (v: unknown) => (v === undefined || v === null ? '' : String(v));
    const SEVERITY_CVSS: Record<string, number> = { Critical: 9.1, High: 7.5, Medium: 5.3, Low: 3.1, Info: 0 };
    const SEVERITY_EXPLOIT: Record<string, Finding['exploitability']> = { Critical: 'High', High: 'High', Medium: 'Medium', Low: 'Low', Info: 'Low' };
    const CONFIDENCE_PCT: Record<string, number> = { Confirmed: 96, Verified: 96, Detected: 78, Suspected: 55, Inconclusive: 35 };
    const MASVS = ['MASVS-STORAGE', 'MASVS-CRYPTO', 'MASVS-AUTH', 'MASVS-NETWORK', 'MASVS-PLATFORM', 'MASVS-CODE', 'MASVS-RESILIENCE', 'MASVS-PRIVACY'];
    const normalizeOwasp = (v: unknown): import('@/types').OwaspMasvsCategory => {
      const s = str(v).toUpperCase();
      return (MASVS.find(m => s.includes(m)) as import('@/types').OwaspMasvsCategory) || 'MASVS-CODE';
    };

    const ta = session.targetApk || {};
    const pkg = str(ta.packageName) || 'unknown.app';
    const slug = pkg.replace(/[^a-zA-Z0-9]+/g, '-').toLowerCase().replace(/^-+|-+$/g, '') || 'app';
    const appId = `app-${slug}`;
    const projId = 'proj-live';
    const projName = 'Live APK Assessments';
    const appName = (str(ta.fileName).replace(/\.apk$/i, '') || pkg.split('.').pop() || 'Application')
      .replace(/[_\-]+/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
    const versionRaw = ta.versionName ? str(ta.versionName) : '1.0';
    const versionLabel = `v${versionRaw}`;
    const when = 'Just now';

    const mapped: Finding[] = list.map((f, i) => {
      const sev = (['Critical', 'High', 'Medium', 'Low', 'Info'].includes(str(f.severity)) ? str(f.severity) : 'Info') as FindingSeverity;
      const loc = str(f.location);
      const confKey = str(f.confidence) || str(f.verificationStatus);
      const evidence = f.evidence;
      return {
        id: `rf-${slug}-${str(f.stableId) || i}`,
        findingNumber: `F-${str(f.stableId) || i + 1}`.slice(0, 16),
        title: str(f.title) || 'Untitled finding',
        severity: sev,
        status: 'Open',
        applicationId: appId,
        applicationName: appName,
        projectId: projId,
        projectName: projName,
        platform: 'Android',
        category: str(f.category) || 'Security Finding',
        cwe: str(f.cwe) || 'CWE-noinfo',
        cvss: SEVERITY_CVSS[sev] ?? 0,
        cvssVector: '',
        owaspCategory: normalizeOwasp(f.owaspCategory),
        confidence: CONFIDENCE_PCT[confKey] ?? 70,
        detectedAt: when,
        assignedTo: 'Unassigned',
        affectedComponent: loc.split(':')[0] || loc || pkg,
        filePath: loc || 'AndroidManifest.xml',
        lineNumber: 0,
        description: str(f.description),
        impact: str(f.description),
        technicalEvidence: typeof evidence === 'string' ? evidence : JSON.stringify(evidence ?? ''),
        remediation: str(f.remediation),
        references: [],
        detectedBy: ['SentinelX Static Core'],
        exploitability: SEVERITY_EXPLOIT[sev] || 'Medium',
        isRealRun: true,
        verificationStatus: str(f.verificationStatus) || undefined,
        sessionId: str(f.sessionId) || session.sessionId,
        sourceTool: str(f.sourceTool) || undefined
      } as Finding;
    });

    const c = (s: string) => mapped.filter(m => m.severity === s).length;
    const breakdown = { critical: c('Critical'), high: c('High'), medium: c('Medium'), low: c('Low'), info: c('Info') };
    const postureScore = Math.max(0, 100 - (breakdown.critical * 15 + breakdown.high * 8 + breakdown.medium * 3 + breakdown.low));

    const versionEntry = {
      version: versionLabel,
      buildNumber: str(ta.versionCode) || '1',
      scanDate: when,
      securityScore: postureScore,
      criticalFindings: breakdown.critical,
      highFindings: breakdown.high,
      totalFindings: mapped.length,
      fileSize: str(ta.fileSizeFormatted) || '—',
      changesSummary: str(session.summary?.summaryNarrative) || 'Autonomous security assessment run.',
      events: [{ type: 'score_change' as const, label: 'Autonomous Analysis Completed', description: `${mapped.length} findings: ${breakdown.critical} Critical, ${breakdown.high} High.` }]
    };

    setApplications(prev => {
      const existing = prev.find(a => a.id === appId);
      if (existing) {
        return prev.map(a => a.id === appId ? {
          ...a,
          currentVersion: versionRaw,
          currentBuild: versionEntry.buildNumber,
          lastAnalyzed: when,
          fileSize: versionEntry.fileSize,
          sha256: str(ta.sha256) || a.sha256,
          minSdk: ta.minSdkVersion ? `API ${str(ta.minSdkVersion)}` : a.minSdk,
          targetSdk: ta.targetSdkVersion ? `API ${str(ta.targetSdkVersion)}` : a.targetSdk,
          versionHistory: [versionEntry, ...a.versionHistory]
        } : a);
      }
      const newApp: Application = {
        id: appId, name: appName, packageName: pkg, platform: 'Android',
        currentVersion: versionRaw, currentBuild: versionEntry.buildNumber,
        projectId: projId, projectName: projName,
        securityScore: postureScore, lastAnalyzed: when, fileSize: versionEntry.fileSize,
        sha256: str(ta.sha256),
        minSdk: ta.minSdkVersion ? `API ${str(ta.minSdkVersion)}` : undefined,
        targetSdk: ta.targetSdkVersion ? `API ${str(ta.targetSdkVersion)}` : undefined,
        status: 'Active', attackSurfaceScore: Math.min(100, mapped.length * 6),
        versionHistory: [versionEntry], iconBg: 'from-rose-600 to-red-900',
        findingsCount: { ...breakdown }
      };
      return [newApp, ...prev];
    });

    setProjects(prev => prev.find(p => p.id === projId) ? prev : [{
      id: projId, name: projName,
      description: 'Applications assessed by the autonomous VulnScope engine.',
      organization: 'VulnScope', environment: 'Production', platforms: ['Android'],
      applicationsCount: 1, lastScan: when, securityScore: 100, openFindingsCount: 0,
      status: 'Healthy', leadEngineer: ANALYST.name, leadAvatar: ANALYST.avatar
    }, ...prev]);

    // Replace prior findings for this app with the fresh run, keep others
    setFindings(prev => [...mapped, ...prev.filter(f => f.applicationId !== appId)]);

    const run: AnalysisRun = {
      id: `an-${slug}-${Date.now()}`,
      runNumber: `AN-${new Date().getFullYear()}-${String(Date.now()).slice(-4)}`,
      applicationId: appId, applicationName: appName, version: versionLabel, platform: 'Android',
      startedAt: when, duration: `${(session.durationSeconds ?? 0)}s`, status: 'Completed',
      checksExecuted: session.totalActionsExecuted ?? 0,
      filesAnalyzed: ta.totalZipEntries ?? 0,
      rulesExecuted: (session.actionsRegistry?.length ?? session.totalActionsExecuted) ?? 0,
      findingsFound: mapped.length,
      findingsBreakdown: { critical: breakdown.critical, high: breakdown.high, medium: breakdown.medium, low: breakdown.low },
      enginesUsed: ['SentinelX Static Core'],
      staticAnalysisScore: postureScore, manifestScore: postureScore, dependencyScore: postureScore
    };
    setAnalyses(prev => [run, ...prev.filter(a => a.applicationId !== appId)]);

    setActivityEvents(prev => [{
      id: `act-${Date.now()}`,
      type: 'analysis_complete',
      title: 'Autonomous Analysis Completed',
      description: `${appName} (${versionLabel}) assessed — ${mapped.length} findings (${breakdown.critical} Critical, ${breakdown.high} High).`,
      timestamp: when,
      user: { ...ANALYST },
      metadata: { applicationName: appName }
    }, ...prev]);

    setSelectedAppId(appId);
    return appId;
  };

  const selectedApplication = applications.find(a => a.id === selectedAppId) || applications[0];

  return (
    <AppStateContext.Provider
      value={{
        projects,
        applications,
        findings,
        attackSurfaceNodes,
        attackSurfaceEdges,
        correlatedIssues,
        analyses,
        teamMembers,
        activityEvents,
        reports,
        engines,
        activeWorkspace,
        setActiveWorkspace,
        selectedAppId,
        setSelectedAppId,
        searchModalOpen,
        setSearchModalOpen,
        notificationsOpen,
        setNotificationsOpen,
        demoModalOpen,
        setDemoModalOpen,
        onboardingOpen,
        setOnboardingOpen,
        resolveFinding,
        updateFindingStatus,
        assignFinding,
        addNewProject,
        addNewApplication,
        addReport,
        inviteMember,
        resetToDefaultData,
        ingestRealRun,
        workspaceScore,
        selectedApplication
      }}
    >
      {children}
    </AppStateContext.Provider>
  );
};

export const useAppState = () => {
  const context = useContext(AppStateContext);
  if (!context) {
    throw new Error('useAppState must be used within an AppStateProvider');
  }
  return context;
};
