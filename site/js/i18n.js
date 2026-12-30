// UI translations. Pure module (no DOM) so it can be unit-tested. Stored data (facet values,
// categories) stays in Spanish internally; only the *display* label is translated.

export const LANGS = { es: 'Español', en: 'English', pt: 'Português', fr: 'Français' };
export const DEFAULT_LANG = 'es';

const CATEGORY = {
  en: {
    'Negocios': 'Business', 'Ingeniería de software': 'Software engineering', 'Idiomas': 'Languages',
    'Matemáticas y estadística': 'Mathematics and statistics', 'Finanzas y economía': 'Finance and economics',
    'Ciencia de datos e IA': 'Data science and AI', 'Ciberseguridad': 'Cybersecurity', 'Ciencias': 'Sciences',
    'Humanidades y derecho': 'Humanities and law', 'Competencias y concursos': 'Competitions and contests',
    'Finanzas cuantitativas': 'Quantitative finance', 'Otro': 'Other',
  },
  pt: {
    'Negocios': 'Negócios', 'Ingeniería de software': 'Engenharia de software', 'Idiomas': 'Idiomas',
    'Matemáticas y estadística': 'Matemática e estatística', 'Finanzas y economía': 'Finanças e economia',
    'Ciencia de datos e IA': 'Ciência de dados e IA', 'Ciberseguridad': 'Cibersegurança', 'Ciencias': 'Ciências',
    'Humanidades y derecho': 'Humanidades e direito', 'Competencias y concursos': 'Competências e concursos',
    'Finanzas cuantitativas': 'Finanças quantitativas', 'Otro': 'Outro',
  },
  fr: {
    'Negocios': 'Affaires', 'Ingeniería de software': 'Génie logiciel', 'Idiomas': 'Langues',
    'Matemáticas y estadística': 'Mathématiques et statistiques', 'Finanzas y economía': 'Finance et économie',
    'Ciencia de datos e IA': 'Science des données et IA', 'Ciberseguridad': 'Cybersécurité', 'Ciencias': 'Sciences',
    'Humanidades y derecho': 'Sciences humaines et droit', 'Competencias y concursos': 'Compétences et concours',
    'Finanzas cuantitativas': 'Finance quantitative', 'Otro': 'Autre',
  },
};

const UI = {
  es: {
    portfolio: 'Portafolio', skip: 'Saltar a los certificados', demo: 'VISTA DE DEMOSTRACIÓN — datos ficticios, no son credenciales reales',
    profiles: 'Perfiles', summary: 'Resumen', filters: 'Filtros', search: 'Buscar', searchPh: 'Buscar por título, institución o habilidad',
    sort: 'Orden', sortNew: 'Más recientes', sortOld: 'Más antiguos', sortTitle: 'Título A–Z', clear: 'Limpiar filtros',
    footer: 'Generado automáticamente a partir de documentos fuente.', noscript: 'Este sitio necesita JavaScript para filtrar los certificados.',
    language: 'Idioma', sectionLabel: 'Certificados', siteTitle: 'Certificados', metaDesc: 'Portafolio de certificados y credenciales verificables.',
    fArea: 'Área', fKind: 'Tipo', fIssuer: 'Institución', fYear: 'Año', fSkills: 'Habilidades',
    certificate: 'Certificado', course: 'Curso', specialization: 'Especialización', 'professional-certificate': 'Certificado profesional',
    badge: 'Insignia', recognition: 'Reconocimiento',
    tools: 'Herramientas', credentials: 'Credenciales', institutions: 'Instituciones', skills: 'Habilidades', period: 'Período',
    seeLess: 'Ver menos', seeMore: 'Ver {n} más', active: '{n} activo(s)', course1: '{n} curso', courseN: '{n} cursos',
    cred1: '{n} credencial', credN: '{n} credenciales', ofTotal: ' de {n}', nested: 'Mostrar cursos dentro de especializaciones ({n})',
    emptyTitle: 'Aún no hay certificados', emptyA: 'Sube un PDF o imagen a la carpeta ', emptyB: ' del repositorio, o abre un issue con el enlace. El sitio se actualiza solo.',
    noResults: 'Sin resultados', noResultsBody: 'Ninguna credencial coincide con estos filtros.',
    loadFail: 'No se pudieron cargar los datos', retry: 'Reintenta en unos minutos.', expired: 'Vencido', expiredParen: 'vencido',
    close: 'Cerrar', preview: 'Vista previa de {t}', verify: 'Verificar credencial', viewDoc: 'Ver documento',
    issuer: 'Institución', type: 'Tipo', issued: 'Emisión', expires: 'Vencimiento', credId: 'ID de credencial', lang: 'Idioma',
    partOf: 'Parte de', includes: 'Incluye {n} cursos', untitled: 'Sin título', unknownIssuer: 'Institución desconocida',
  },
  en: {
    portfolio: 'Portfolio', skip: 'Skip to certificates', demo: 'DEMO VIEW — fictional data, not real credentials',
    profiles: 'Profiles', summary: 'Summary', filters: 'Filters', search: 'Search', searchPh: 'Search by title, institution or skill',
    sort: 'Sort', sortNew: 'Newest', sortOld: 'Oldest', sortTitle: 'Title A–Z', clear: 'Clear filters',
    footer: 'Automatically generated from source documents.', noscript: 'This site needs JavaScript to filter the certificates.',
    language: 'Language', sectionLabel: 'Certificates', siteTitle: 'Certificates', metaDesc: 'Portfolio of certificates and verifiable credentials.',
    fArea: 'Area', fKind: 'Type', fIssuer: 'Institution', fYear: 'Year', fSkills: 'Skills',
    certificate: 'Certificate', course: 'Course', specialization: 'Specialization', 'professional-certificate': 'Professional certificate',
    badge: 'Badge', recognition: 'Recognition',
    tools: 'Tools', credentials: 'Credentials', institutions: 'Institutions', skills: 'Skills', period: 'Period',
    seeLess: 'Show less', seeMore: 'Show {n} more', active: '{n} active', course1: '{n} course', courseN: '{n} courses',
    cred1: '{n} credential', credN: '{n} credentials', ofTotal: ' of {n}', nested: 'Show courses inside specializations ({n})',
    emptyTitle: 'No certificates yet', emptyA: 'Upload a PDF or image to the ', emptyB: ' folder of the repository, or open an issue with the link. The site updates itself.',
    noResults: 'No results', noResultsBody: 'No credential matches these filters.',
    loadFail: 'Could not load the data', retry: 'Try again in a few minutes.', expired: 'Expired', expiredParen: 'expired',
    close: 'Close', preview: 'Preview of {t}', verify: 'Verify credential', viewDoc: 'View document',
    issuer: 'Institution', type: 'Type', issued: 'Issued', expires: 'Expires', credId: 'Credential ID', lang: 'Language',
    partOf: 'Part of', includes: 'Includes {n} courses', untitled: 'Untitled', unknownIssuer: 'Unknown institution',
  },
  pt: {
    portfolio: 'Portfólio', skip: 'Ir para os certificados', demo: 'VERSÃO DE DEMONSTRAÇÃO — dados fictícios, não são credenciais reais',
    profiles: 'Perfis', summary: 'Resumo', filters: 'Filtros', search: 'Buscar', searchPh: 'Buscar por título, instituição ou habilidade',
    sort: 'Ordem', sortNew: 'Mais recentes', sortOld: 'Mais antigos', sortTitle: 'Título A–Z', clear: 'Limpar filtros',
    footer: 'Gerado automaticamente a partir de documentos de origem.', noscript: 'Este site precisa de JavaScript para filtrar os certificados.',
    language: 'Idioma', sectionLabel: 'Certificados', siteTitle: 'Certificados', metaDesc: 'Portfólio de certificados e credenciais verificáveis.',
    fArea: 'Área', fKind: 'Tipo', fIssuer: 'Instituição', fYear: 'Ano', fSkills: 'Habilidades',
    certificate: 'Certificado', course: 'Curso', specialization: 'Especialização', 'professional-certificate': 'Certificado profissional',
    badge: 'Distintivo', recognition: 'Reconhecimento',
    tools: 'Ferramentas', credentials: 'Credenciais', institutions: 'Instituições', skills: 'Habilidades', period: 'Período',
    seeLess: 'Ver menos', seeMore: 'Ver mais {n}', active: '{n} ativo(s)', course1: '{n} curso', courseN: '{n} cursos',
    cred1: '{n} credencial', credN: '{n} credenciais', ofTotal: ' de {n}', nested: 'Mostrar cursos dentro de especializações ({n})',
    emptyTitle: 'Ainda não há certificados', emptyA: 'Envie um PDF ou imagem para a pasta ', emptyB: ' do repositório, ou abra uma issue com o link. O site se atualiza sozinho.',
    noResults: 'Sem resultados', noResultsBody: 'Nenhuma credencial corresponde a estes filtros.',
    loadFail: 'Não foi possível carregar os dados', retry: 'Tente novamente em alguns minutos.', expired: 'Vencido', expiredParen: 'vencido',
    close: 'Fechar', preview: 'Pré-visualização de {t}', verify: 'Verificar credencial', viewDoc: 'Ver documento',
    issuer: 'Instituição', type: 'Tipo', issued: 'Emissão', expires: 'Validade', credId: 'ID da credencial', lang: 'Idioma',
    partOf: 'Parte de', includes: 'Inclui {n} cursos', untitled: 'Sem título', unknownIssuer: 'Instituição desconhecida',
  },
  fr: {
    portfolio: 'Portfolio', skip: 'Aller aux certificats', demo: 'VERSION DE DÉMONSTRATION — données fictives, ce ne sont pas de vraies attestations',
    profiles: 'Profils', summary: 'Résumé', filters: 'Filtres', search: 'Rechercher', searchPh: 'Rechercher par titre, établissement ou compétence',
    sort: 'Tri', sortNew: 'Plus récents', sortOld: 'Plus anciens', sortTitle: 'Titre A–Z', clear: 'Effacer les filtres',
    footer: 'Généré automatiquement à partir des documents sources.', noscript: 'Ce site nécessite JavaScript pour filtrer les certificats.',
    language: 'Langue', sectionLabel: 'Certificats', siteTitle: 'Certificats', metaDesc: 'Portfolio de certificats et d’attestations vérifiables.',
    fArea: 'Domaine', fKind: 'Type', fIssuer: 'Établissement', fYear: 'Année', fSkills: 'Compétences',
    certificate: 'Certificat', course: 'Cours', specialization: 'Spécialisation', 'professional-certificate': 'Certificat professionnel',
    badge: 'Badge', recognition: 'Distinction',
    tools: 'Outils', credentials: 'Attestations', institutions: 'Établissements', skills: 'Compétences', period: 'Période',
    seeLess: 'Voir moins', seeMore: 'Voir {n} de plus', active: '{n} actif(s)', course1: '{n} cours', courseN: '{n} cours',
    cred1: '{n} attestation', credN: '{n} attestations', ofTotal: ' sur {n}', nested: 'Afficher les cours dans les spécialisations ({n})',
    emptyTitle: 'Aucun certificat pour le moment', emptyA: 'Déposez un PDF ou une image dans le dossier ', emptyB: ' du dépôt, ou ouvrez une issue avec le lien. Le site se met à jour seul.',
    noResults: 'Aucun résultat', noResultsBody: 'Aucune attestation ne correspond à ces filtres.',
    loadFail: 'Impossible de charger les données', retry: 'Réessayez dans quelques minutes.', expired: 'Expiré', expiredParen: 'expiré',
    close: 'Fermer', preview: 'Aperçu de {t}', verify: 'Vérifier l’attestation', viewDoc: 'Voir le document',
    issuer: 'Établissement', type: 'Type', issued: 'Émission', expires: 'Expiration', credId: 'ID de l’attestation', lang: 'Langue',
    partOf: 'Fait partie de', includes: 'Comprend {n} cours', untitled: 'Sans titre', unknownIssuer: 'Établissement inconnu',
  },
};

export const isLang = (l) => typeof l === 'string' && Object.hasOwn(LANGS, l);

/** Priority: explicit ?lang= → saved choice → browser languages → default. */
export function detectLang({ query = '', saved = null, navigatorLangs = [] } = {}) {
  const q = new URLSearchParams(String(query).replace(/^\?/, '')).get('lang');
  if (isLang(q)) return q;
  if (isLang(saved)) return saved;
  for (const l of navigatorLangs || []) {
    const base = String(l || '').toLowerCase().split('-')[0];
    if (isLang(base)) return base;
  }
  return DEFAULT_LANG;
}

export function t(lang, key, vars = {}) {
  const dict = UI[isLang(lang) ? lang : DEFAULT_LANG];
  const raw = dict[key] ?? UI[DEFAULT_LANG][key] ?? key;
  return raw.replace(/\{(\w+)\}/g, (_, k) => String(vars[k] ?? ''));
}

export const categoryLabel = (lang, cat) => CATEGORY[lang]?.[cat] ?? cat;
export const intlLocale = (lang) => (isLang(lang) ? lang : DEFAULT_LANG);
export const uiKeys = () => Object.keys(UI[DEFAULT_LANG]);
export const dictFor = (lang) => UI[lang];
