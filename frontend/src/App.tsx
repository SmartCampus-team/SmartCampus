import { lazy, Suspense, useCallback, useState } from 'react'
import { canBook } from './api/bookings'
import { loadSession, saveSession, type Session, type SessionUser } from './auth/session'
import AppLayout from './components/AppLayout'
import AccountsPage from './pages/AccountsPage'
import AllRequestsPage, { ALL_REQUESTS_PATH, PENDING_REQUESTS_PATH } from './pages/AllRequestsPage'
import ApprovalsPage, { APPROVALS_PATH } from './pages/ApprovalsPage'
import AuditPage, { AUDIT_PATH } from './pages/AuditPage'
import EquipmentPage from './pages/EquipmentPage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import HomePage from './pages/HomePage'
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
import RoomPlanningPage from './pages/RoomPlanningPage'
import RoomsPage from './pages/RoomsPage'
import SettingsPage, { SETTINGS_PATH } from './pages/SettingsPage'
import StatusPage from './pages/StatusPage'
import { matchPath, navigate, useLocation, type Location } from './router'

// SC-61 : les tableaux de bord chargent Recharts ; ils arrivent dans un fichier à part, au premier affichage,
// pour que les autres pages restent légères
const OccupationPage = lazy(() => import('./pages/OccupationPage'))
const OCCUPATION_PATH = '/gestion/occupation'
const RequestsDashboardPage = lazy(() => import('./pages/RequestsDashboardPage')) // SC-63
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
    // SC-35 : « Mes demandes », réservé à l'étudiant (l'API répond 403 aux autres rôles)
    if (session.user.role !== 'etudiant') return <Forbidden />
    return <MyRequestsPage session={session} location={location} />
  }
  if (path === ALL_REQUESTS_PATH || path === PENDING_REQUESTS_PATH) {
    // SC-37 : toutes les demandes et les demandes en attente, pour l'agent de scolarité (l'API répond 403 sinon)
    if (session.user.role !== 'scolarite') return <Forbidden />
    return <AllRequestsPage session={session} location={location} pending={path === PENDING_REQUESTS_PATH} />
  }
  if (path === '/demandes/nouvelle') {
    // SC-34 : seul l'étudiant dépose une demande ; l'API refuse aussi les autres rôles (403)
    if (session.user.role !== 'etudiant') return <Forbidden />
    return <NewRequestPage session={session} />
  }
  const request = matchPath('/demandes/:id', path)
  if (request && /^\d+$/.test(request.id)) {
    // SC-36 : l'étudiant (ses demandes) et l'agent de scolarité (toutes) ; 403 pour les autres rôles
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
  if (path === APPROVALS_PATH) {
    // SC-50 : demandes d'amphithéâtre et hors quota, réservé au gestionnaire (l'API refuse aussi : 403)
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <ApprovalsPage session={session} />
  }
  if (path === MY_INCIDENTS_PATH) {
    // SC-56 : « Mes signalements », pour l'étudiant et l'enseignant (l'API refuse aussi les autres rôles : 403)
    if (!canBook(session.user.role)) return <Forbidden />
    return <MyIncidentsPage session={session} />
  }
  if (path === REPORT_INCIDENT_PATH) {
    // SC-55 : l'étudiant et l'enseignant signalent un incident (l'API refuse aussi les autres rôles : 403)
    if (!canBook(session.user.role)) return <Forbidden />
    return <ReportIncidentPage session={session} location={location} />
  }
  if (path === INCIDENTS_PATH) {
    // SC-55 : tous les incidents, pour le gestionnaire des salles seulement
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <IncidentsPage session={session} />
  }
  if (path === REQUESTS_DASHBOARD_PATH) {
    // SC-63 : tableau de bord de la scolarité (l'API refuse aussi les autres rôles : 403)
    if (session.user.role !== 'scolarite') return <Forbidden />
    return <RequestsDashboardPage session={session} location={location} />
  }
  if (path === OCCUPATION_PATH) {
    // SC-61 : tableau de bord d'occupation, réservé au gestionnaire (l'API refuse aussi : 403)
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <OccupationPage session={session} location={location} />
  }
  if (path === '/gestion/equipements') {
    // SC-31 : catalogue d'équipements, réservé au gestionnaire (l'API refuse aussi : 403)
    if (session.user.role !== 'gestionnaire') return <Forbidden />
    return <EquipmentPage session={session} />
  }
  if (path === '/admin/comptes') {
    // L'API refuse aussi (403) : ce contrôle évite seulement d'afficher une page inutilisable
    if (session.user.role !== 'administrateur') return <Forbidden />
    return <AccountsPage session={session} />
  }
  if (path === AUDIT_PATH) {
    // SC-60 : historique des actions sensibles, réservé à l'administrateur (l'API refuse aussi : 403)
    if (session.user.role !== 'administrateur') return <Forbidden />
    return <AuditPage session={session} location={location} />
  }
  if (path === SETTINGS_PATH) {
    // SC-59 : règles de gestion, réservé à l'administrateur (l'API refuse aussi : 403)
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
    // Le message « mot de passe modifié » ne doit pas réapparaître à la prochaine déconnexion
    if (window.location.hash.includes('motdepasse=')) navigate('/', { replace: true })
  }, [])

  // Nom ou rôle modifié (rafraîchi par l'API) : la session enregistrée suit
  const handleUserUpdated = useCallback((user: SessionUser) => {
    setSession((current) => {
      if (!current || JSON.stringify(current.user) === JSON.stringify(user)) return current
      const next = { ...current, user }
      saveSession(next)
      return next
    })
  }, [])

  // Pages du mot de passe oublié : accessibles avec ou sans session (lien reçu par e-mail)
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
