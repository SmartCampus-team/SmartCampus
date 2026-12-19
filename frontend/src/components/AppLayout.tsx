// Mise en page des pages connectées (SC-17, SC-20, SC-21, SC-19, SC-28, SC-35, SC-37) : barre du haut, navigation selon le rôle,
// déconnexion (SC-15) et retour à la connexion quand le jeton expire. SC-46 : icône des notifications.
// SC-55 : entrée « Incidents » du gestionnaire des salles. SC-56 : « Mes signalements ». SC-59 : « Paramètres ».
// SC-60 : « Historique » de l'administrateur.

import { useEffect, useState, type ComponentType, type ReactNode } from 'react'
import { fetchMe, logout, setUnauthorizedHandler } from '../api/client'
import { clearSession, isExpired, ROLE_LABELS, type Role, type Session, type SessionUser } from '../auth/session'
import { Link } from '../router'
import Avatar, { useProfilePhoto } from './Avatar'
import NotificationBell from './NotificationBell'
import {
  AlertIcon,
  CalendarCheckIcon,
  CheckIcon,
  ClockIcon,
  FileIcon,
  HomeIcon,
  LogoutIcon,
  SearchIcon,
  SettingsIcon,
  UsersIcon,
  type IconProps,
} from './icons'

interface NavItem {
  to: string
  label: string
  Icon: ComponentType<IconProps>
  roles?: Role[] // absent : tous les rôles
  isActive: (path: string) => boolean
}

const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Accueil', Icon: HomeIcon, isActive: (path) => path === '/' },
  {
    to: '/salles',
    label: 'Salles',
    Icon: SearchIcon,
    isActive: (path) => path === '/salles' || path.startsWith('/salles/'),
  },
  {
    to: '/reservations',
    label: 'Mes réservations',
    Icon: CalendarCheckIcon,
    roles: ['etudiant', 'enseignant'],
    isActive: (path) => path === '/reservations',
  },
  {
    to: '/demandes',
    label: 'Mes demandes',
    Icon: FileIcon,
    roles: ['etudiant'],
    isActive: (path) => path === '/demandes' || path.startsWith('/demandes/'),
  },
  {
    to: '/incidents',
    label: 'Signalements', // titre de la page : « Mes signalements »
    Icon: AlertIcon,
    roles: ['etudiant', 'enseignant'],
    isActive: (path) => path === '/incidents' || path === '/incidents/nouveau',
  },
  {
    to: '/scolarite/demandes/en-attente',
    label: 'Demandes',
    Icon: FileIcon,
    roles: ['scolarite'],
    // Toutes les demandes, en attente, et le détail ouvert depuis ces listes (SC-37)
    isActive: (path) => path.startsWith('/scolarite/demandes') || path.startsWith('/demandes/'),
  },
  {
    to: '/gestion/salles',
    label: 'Gestion des salles',
    Icon: SettingsIcon,
    roles: ['gestionnaire'],
    // Salles et catalogue d'équipements (SC-31) ; demandes à valider (SC-50) et incidents (SC-55) à part
    isActive: (path) =>
      path.startsWith('/gestion/') && path !== '/gestion/validations' && path !== '/gestion/incidents',
  },
  {
    to: '/gestion/validations',
    label: 'Validations',
    Icon: CheckIcon,
    roles: ['gestionnaire'],
    isActive: (path) => path === '/gestion/validations',
  },
  {
    to: '/gestion/incidents',
    label: 'Incidents',
    Icon: AlertIcon,
    roles: ['gestionnaire'],
    isActive: (path) => path === '/gestion/incidents',
  },
  {
    to: '/admin/comptes',
    label: 'Comptes',
    Icon: UsersIcon,
    roles: ['administrateur'],
    isActive: (path) => path === '/admin/comptes',
  },
  {
    to: '/admin/parametres',
    label: 'Paramètres',
    Icon: SettingsIcon,
    roles: ['administrateur'],
    isActive: (path) => path === '/admin/parametres',
  },
  {
    to: '/admin/historique',
    label: 'Historique',
    Icon: ClockIcon,
    roles: ['administrateur'],
    isActive: (path) => path === '/admin/historique',
  },
]

interface Props {
  session: Session
  path: string
  onLoggedOut: () => void
  onUserUpdated: (user: SessionUser) => void
  children: ReactNode
}

export default function AppLayout({ session, path, onLoggedOut, onUserUpdated, children }: Props) {
  const [busy, setBusy] = useState(false)
  const { user } = session
  const photoUrl = useProfilePhoto(session)

  useEffect(() => {
    setUnauthorizedHandler(onLoggedOut)

    const checkExpiry = () => {
      if (isExpired(session)) {
        clearSession()
        onLoggedOut()
      }
    }
    window.addEventListener('focus', checkExpiry)
    document.addEventListener('visibilitychange', checkExpiry)

    return () => {
      setUnauthorizedHandler(null)
      window.removeEventListener('focus', checkExpiry)
      document.removeEventListener('visibilitychange', checkExpiry)
    }
    // Relancé seulement si le jeton change : modifier le nom affiché ne recrée pas les écouteurs
  }, [session.accessToken, onLoggedOut])

  // Rafraîchit le nom et le rôle affichés (un administrateur a pu les modifier)
  useEffect(() => {
    fetchMe(session)
      .then(onUserUpdated)
      .catch(() => {
        // Profil non rafraîchi : celui de la session reste affiché
      })
  }, [session.accessToken, onUserUpdated])

  // Sur un téléphone, la navigation défile en largeur : l'entrée de la page ouverte reste visible (SC-56)
  useEffect(() => {
    const active = document.querySelector<HTMLElement>('.topnav .is-active')
    const nav = active?.parentElement
    if (!active || !nav || nav.scrollWidth <= nav.clientWidth) return
    const offset = active.getBoundingClientRect().left - nav.getBoundingClientRect().left + nav.scrollLeft
    nav.scrollLeft = Math.max(0, offset - (nav.clientWidth - active.offsetWidth) / 2)
  }, [path])

  async function handleLogout() {
    setBusy(true)
    try {
      await logout(session)
    } catch {
      // Même si l'API est injoignable, la session locale est effacée (voir logout)
    } finally {
      onLoggedOut()
    }
  }

  const items = NAV_ITEMS.filter((item) => !item.roles || item.roles.includes(user.role))

  return (
    <div className="app-shell">
      {/* Lien d'évitement : l'ancre de l'URL sert à la navigation, d'où le focus posé à la main */}
      <a
        className="skip-link"
        href="#contenu"
        onClick={(event) => {
          event.preventDefault()
          document.getElementById('contenu')?.focus()
        }}
      >
        Aller au contenu
      </a>

      {/* Cinq entrées ou plus (gestionnaire, SC-55) : la barre se fait plus compacte, voir styles.css */}
      <header className={items.length >= 5 ? 'topbar topbar-crowded' : 'topbar'}>
        <div className="topbar-inner home-container">
          <Link to="/" className="topbar-brand wordmark-link" aria-label="SmartCampus, accueil">
            <span className="wordmark">
              Smart<span>Campus</span>
            </span>
          </Link>

          <nav className="topnav" aria-label="Navigation principale">
            {items.map(({ to, label, Icon, isActive }) => {
              const active = isActive(path)
              return (
                <Link
                  key={to}
                  to={to}
                  className={active ? 'topnav-link is-active' : 'topnav-link'}
                  aria-current={active ? 'page' : undefined}
                >
                  <Icon />
                  {label}
                </Link>
              )
            })}
          </nav>

          <NotificationBell session={session} active={path === '/notifications'} />

          <Link
            to="/profil"
            className={path === '/profil' ? 'topbar-user topbar-user-link is-active' : 'topbar-user topbar-user-link'}
            aria-label={`Mon profil : ${user.full_name}, ${ROLE_LABELS[user.role]}`}
            aria-current={path === '/profil' ? 'page' : undefined}
            title="Mon profil"
          >
            <Avatar name={user.full_name} photoUrl={photoUrl} />
            <span className="topbar-user-text" aria-hidden="true">
              <strong>{user.full_name}</strong>
              <span>{ROLE_LABELS[user.role]}</span>
            </span>
          </Link>

          <button type="button" className="button-secondary logout" onClick={handleLogout} disabled={busy}>
            <LogoutIcon />
            <span className="logout-label">{busy ? 'Déconnexion…' : 'Se déconnecter'}</span>
          </button>
        </div>
      </header>

      <main id="contenu" className="app-main home-container" tabIndex={-1}>
        {children}
      </main>
    </div>
  )
}
