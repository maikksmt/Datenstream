import type { Dashboard } from '../../api/types'
import { formatAge } from '../../lib/format'

const BKG_SOURCES =
  'https://sgx.geodatenzentrum.de/web_public/gdz/datenquellen/datenquellen_vg_nuts.pdf'

interface Props {
  dashboard: Dashboard | null
  now: number
  /** Zusatz des Betreibers; ersetzt die Quellenangabe nicht. */
  note?: string
}

/** Quelle, Alter, Lizenz und Hinweis bleiben in jeder Ansicht sichtbar. */
export function Footer({ dashboard, now, note }: Props) {
  const source = dashboard?.source
  const imported = dashboard?.last_successful_import_at
  return (
    <footer className="footer">
      <p className="disclaimer">
        <strong>Keine amtliche Hochwasserwarnung.</strong> Ungeprüfte Rohdaten ohne Gewähr.
        {note && ` ${note}`}
      </p>
      <p>
        Quelle:{' '}
        {source ? (
          <>
            {source.attribution}
            {source.license_name && (
              <>
                {' '}
                (<a href={source.license_url}>{source.license_name}</a>)
              </>
            )}
          </>
        ) : (
          'noch nicht geladen'
        )}
        {' · '}
        {imported
          ? `letzter erfolgreicher Abruf ${formatAge(now - Date.parse(imported))}`
          : 'noch kein erfolgreicher Abruf'}
      </p>
      <p>
        Karte: © <a href="https://www.bkg.bund.de">BKG</a> (2026){' '}
        <a href="https://www.govdata.de/dl-de/by-2-0">dl-de/by-2-0</a>, Daten verändert ·{' '}
        <a href={BKG_SOURCES}>Datenquellen</a>
      </p>
    </footer>
  )
}
