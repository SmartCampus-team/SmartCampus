// Accueil de SmartCampus (SC-11, SC-17, SC-25, SC-34, SC-35, SC-37) : la barre du haut est dans AppLayout ;
// chaque service devient un lien quand son écran est livré, éventuellement différent selon le rôle.
// SC-62 : l'étudiant voit en arrivant où en sont ses demandes, à la place de la bannière.

import type { ComponentType } from 'react'
import { ROLE_LABELS, type Role, type Session } from '../auth/session'
import {
  ArrowIcon,
  BuildingIcon,
  CalendarCheckIcon,
  CalendarIcon,
  FileIcon,
  MailIcon,
  SearchIcon,
  UserIcon,
  type IconProps,
} from '../components/icons'
import { Link } from '../router'
import StudentHome from './StudentHome'

interface Props {
  session: Session
}

interface Service {
  title: string
  description: string
  Icon: ComponentType<IconProps>
  to?: string // page disponible
  links?: Partial<Record<Role, string>> // page propre à un rôle (prioritaire sur to)
  sprint?: number // sinon, sprint qui la livre (cahier des charges, chapitre 8)
}

const SERVICES: Service[] = [
  {
    title: 'Recherche de salle',
    description: "Consultez la disponibilité des salles et trouvez l'espace adapté à vos besoins.",
    Icon: SearchIcon,
    to: '/salles',
  },
  {
    title: 'Réservation de salle',
    description: 'Réservez une salle en quelques clics pour vos cours, réunions ou événements.',
    Icon: CalendarCheckIcon,
    to: '/salles', // SC-25 : on réserve une salle libre trouvée par la recherche ou depuis son planning
  },
  {
    title: 'Démarches administratives',
    description: "Effectuez vos demandes administratives en ligne et suivez leur état d'avancement.",
    Icon: FileIcon,
    // L'étudiant suit et dépose ses demandes (SC-35) ; la scolarité les traite (SC-37)
    links: { etudiant: '/demandes', scolarite: '/scolarite/demandes/en-attente' },
  },
]

function formatToday(): string {
  const label = new Date().toLocaleDateString('fr-FR', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
  return label.charAt(0).toUpperCase() + label.slice(1)
}

export default function HomePage({ session }: Props) {
  const { user } = session
  const firstName = user.full_name.trim().split(/\s+/)[0] || user.full_name
  const roleLabel = ROLE_LABELS[user.role]

  return (
    <>
      <section className="home-greeting">
        <div>
          <div className="home-title-row">
            <h1>Bonjour, {firstName}</h1>
          </div>
          <p className="home-subtitle">Bon retour sur SmartCampus</p>
        </div>

        <div className="home-meta">
          <p className="home-meta-date">
            <CalendarIcon />
            {formatToday()}
          </p>
        </div>
      </section>

      {user.role === 'etudiant' ? (
        <StudentHome session={session} />
      ) : (
        <section className="home-hero" aria-labelledby="hero-title">
          <div className="home-hero-text">
            <h2 id="hero-title">Tout votre campus, au même endroit.</h2>
            <p>Réservez vos espaces, effectuez vos démarches et suivez vos demandes en toute simplicité.</p>
            <span className="home-hero-rule" aria-hidden="true" />
          </div>
          <div className="home-hero-art" aria-hidden="true">
            <img src="/login-illustration.svg" alt="" />
          </div>
        </section>
      )}

      <section id="services" className="home-section" aria-labelledby="services-title">
        <h2 id="services-title" className="home-section-title">
          Services campus
        </h2>
        <ul className="service-grid">
          {SERVICES.map(({ title, description, Icon, links, sprint, ...service }) => {
            const to = links?.[user.role] ?? service.to
            return (
              <li key={title} className={to ? 'service-card is-available' : 'service-card'}>
                <span className="service-icon">
                  <Icon />
                </span>
                <div>
                  <h3>
                    {to ? (
                      <Link to={to} className="service-link">
                        {title}
                        <ArrowIcon className="service-link-arrow" />
                      </Link>
                    ) : (
                      title
                    )}
                  </h3>
                  {!to && sprint && <span className="sprint-badge">Sprint {sprint}</span>}
                  <p>{description}</p>
                </div>
              </li>
            )
          })}
        </ul>
      </section>

      <section className="home-section" aria-labelledby="account-title">
        <h2 id="account-title" className="home-section-title">
          Votre compte
        </h2>
        <div className="account-card">
          <div className="account-person">
            <span className="account-avatar">
              <UserIcon />
            </span>
            <div>
              <strong>{user.full_name}</strong>
              <span>{roleLabel}</span>
            </div>
          </div>
          <dl className="account-details">
            <div className="account-item">
              <dt>
                <MailIcon />
                E-mail institutionnel
              </dt>
              <dd>{user.email}</dd>
            </div>
            <div className="account-item">
              <dt>
                <BuildingIcon />
                Établissement
              </dt>
              <dd>ENSA Khouribga</dd>
            </div>
          </dl>
        </div>
      </section>
    </>
  )
}
