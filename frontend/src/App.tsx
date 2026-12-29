import { lazy, Suspense, useCallback, useState } from 'react'
import { canBook } from './api/bookings'
import { loadSession, saveSession, type Session, type SessionUser } from './auth/session'
import AppLayout from './components/AppLayout'
import AccountsPage from './pages/AccountsPage'
import AllRequestsPage, { ALL_REQUESTS_PATH, PENDING_REQUESTS_PATH } from './pages/AllRequestsPage'
import ApprovalsPage, { APPROVALS_PATH } from './pages/ApprovalsPage'
import AuditPage, { AUDIT_PATH } from './pages/AuditPage'
import EquipmentPage from './pages/EquipmentPage'
import AllBookingsPage, { ALL_BOOKINGS_PATH } from './pages/AllBookingsPage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import HomePage from './pages/HomePage'
import IncidentHistoryPage, { INCIDENT_HISTORY_PATH } from './pages/IncidentHistoryPage'
import IncidentsPage, { INCIDENTS_PATH } from './pages/IncidentsPage'
import LoginPage from './pages/LoginPage'
import ManageRoomsPage from './pages/ManageRoomsPage'
import MyBookingsPage from './pages/MyBookingsPage'
import MyIncidentsPage, { MY_INCIDENTS_PATH } from './pages/MyIncidentsPage'
import MyRequestsPage from './pages/MyRequestsPage'
import NewRequestPage from './pages/NewRequestPage'
import NotificationsPage from './pages/NotificationsPage'
import ProfilePage from './pages/ProfilePage'
import ReportIncidentPage, { REPORT_INCIDENT_PATH } from './pages/ReportIncidentPage'
import RequestDetailPage from './pages/RequestDetailPage'
import ResetPasswordPage from './pages/ResetPasswordPage'
import RoomQrCodesPage, { QR_CODES_PATH } from './pages/RoomQrCodesPage'
import RoomPlanningPage from './pages/RoomPlanningPage'
import RoomsPage from './pages/RoomsPage'
import SettingsPage, { SETTINGS_PATH } from './pages/SettingsPage'
import StatusPage from './pages/StatusPage'
import { matchPath, navigate, useLocation, type Location } from './router'


const OccupationPage = lazy(() => import('./pages/OccupationPage'))
const OCCUPATION_PATH = '/gestion/occupation'
const RequestsDashboardPage = lazy(() => import('./pages/RequestsDashboardPage')) 
const REQUESTS_DASHBOARD_PATH = '/scolarite/tableau-de-bord'

function Forbidden() {
  return <StatusPage title="Accès refusé" message="Votre rôle ne permet pas d'ouvrir cette page." />
}

function renderPage(session: Session, location: Location, onUserUpdated: (user: SessionUser) => void) {
  const { path } = location
  if (path === '/') return <HomePage session={session} />
  if (path === '/profil') return <ProfilePage session={session} onUserUpdated={onUserUpdated} />
  // SC-46 : centre de notifications, pour tous les rôles (chacun ne voit que les siennes)
  if (path === '/notifications') return <NotificationsPage session={session} />
  if (path === '/salles') return <RoomsPage session={session} location={location} />
  if (path === '/reservations') {
    // SC-28 : l'étudiant et l'enseignant ont des réservations ; l'API refuse aussi les autres rôles (403)
    if (!canBook(session.user.role)) return <Forbidden />
    return <MyBookingsPage session={session} location={location} />
  }
  if (path === '/demandes') {
    
    if (session.user.role !== 'etudiant') return <Forbidden />
    return <MyRequestsPage session={session} location={location} />
  }
  if (path === ALL_REQUESTS_PATH || path === PENDING_REQUESTS_PATH) {
    
    if (session.user.role !== 'scolarite') return <Forbidden />
    return <AllRequestsPage session={session} location={location} pending={path === PENDING_REQUESTS_PATH} />
  }
  if (path === '/demandes/nouvelle') {
   
    if (session.user.role !== 'etudiant') return <Forbidden />
    return <NewRequestPage session={session} />
  }
  const request = matchPath('/demandes/:id', path)
  if (request && /^\d+$/.test(request.id)) {
   
    if (session.user.role !== 'etudiant' && session.user.role !== 'scolarite') return <Forbidden />
    return (
      <RequestDetailPage
        key={request.id}
        session={session}
        requestId={Number(request.id)}
        back={location.query.get('retour')}
      />
    )
  }
  const room = matchPath('/salles/:id', path)
  if (room && /^\d+$/.test(room.id)) {
    return <RoomPlanningPage key={room.id} session={session} roomId={Number(room.id)} location={location} />
  }
  if (path === '/gestion/salles') {
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <ManageRoomsPage session={session} />
  }
  if (path === QR_CODES_PATH) {
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <RoomQrCodesPage session={session} location={location} />
  }
  if (path === ALL_BOOKINGS_PATH) {
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <AllBookingsPage session={session} location={location} />
  }
  if (path === APPROVALS_PATH) {
    
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <ApprovalsPage session={session} />
  }
  if (path === MY_INCIDENTS_PATH) {
    
    if (!canBook(session.user.role)) return <Forbidden />
    return <MyIncidentsPage session={session} />
  }
  if (path === REPORT_INCIDENT_PATH) {
    
    if (!canBook(session.user.role)) return <Forbidden />
    return <ReportIncidentPage session={session} location={location} />
  }
  if (path === INCIDENT_HISTORY_PATH) {
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <IncidentHistoryPage session={session} location={location} />
  }
  if (path === INCIDENTS_PATH) {
    
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <IncidentsPage session={session} />
  }
  if (path === REQUESTS_DASHBOARD_PATH) {
   
    if (session.user.role !== 'scolarite') return <Forbidden />
    return <RequestsDashboardPage session={session} location={location} />
  }
  if (path === OCCUPATION_PATH) {
    
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <OccupationPage session={session} location={location} />
  }
  if (path === '/gestion/equipements') {
    
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <EquipmentPage session={session} />
  }
  if (path === '/admin/comptes') {
   
    if (session.user.role !== 'administrateur') return <Forbidden />
    return <AccountsPage session={session} />
  }
  if (path === AUDIT_PATH) {
    
    if (session.user.role !== 'administrateur') return <Forbidden />
    return <AuditPage session={session} location={location} />
  }
  if (path === SETTINGS_PATH) {
   
    if (session.user.role !== 'administrateur') return <Forbidden />
    return <SettingsPage session={session} />
  }
  return <StatusPage title="Page introuvable" message="Cette adresse ne correspond à aucune page de SmartCampus." />
}

export default function App() {
  const [session, setSession] = useState<Session | null>(() => loadSession())
  const location = useLocation()

  const handleLoggedOut = useCallback(() => setSession(null), [])

  const handleLoggedIn = useCallback((next: Session) => {
    setSession(next)
   
    if (window.location.hash.includes('motdepasse=')) navigate('/', { replace: true })
  }, [])

  
  const handleUserUpdated = useCallback((user: SessionUser) => {
    setSession((current) => {
      if (!current || JSON.stringify(current.user) === JSON.stringify(user)) return current
      const next = { ...current, user }
      saveSession(next)
      return next
    })
  }, [])

  
  if (location.path === '/mot-de-passe-oublie') return <ForgotPasswordPage />
  if (location.path === '/reinitialiser') {
    return <ResetPasswordPage token={location.query.get('token')} />
  }

  if (!session) {
    const notice =
      location.query.get('motdepasse') === 'modifie'
        ? 'Mot de passe modifié. Connectez-vous avec votre nouveau mot de passe.'
        : null
    return <LoginPage onLoggedIn={handleLoggedIn} notice={notice} />
  }

  return (
    <AppLayout
      session={session}
      path={location.path}
      onLoggedOut={handleLoggedOut}
      onUserUpdated={handleUserUpdated}
    >
      <Suspense fallback={<p className="loading">Chargement de la page…</p>}>
        {renderPage(session, location, handleUserUpdated)}
      </Suspense>
    </AppLayout>
  )
}
