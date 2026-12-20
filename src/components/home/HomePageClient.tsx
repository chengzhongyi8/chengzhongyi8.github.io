'use client';

import { motion } from 'framer-motion';
import Profile from '@/components/home/Profile';
import About from '@/components/home/About';
import SelectedPublications from '@/components/home/SelectedPublications';
import News, { NewsItem } from '@/components/home/News';
import PublicationsList from '@/components/publications/PublicationsList';
import TextPage from '@/components/pages/TextPage';
import CardPage from '@/components/pages/CardPage';
import type { SiteConfig } from '@/lib/config';
import { Publication } from '@/types/publication';
import { CardPageConfig, PublicationPageConfig, TextPageConfig } from '@/types/page';
import { useLocaleStore } from '@/lib/stores/localeStore';

interface SectionConfig {
  id: string;
  type: 'markdown' | 'publications' | 'list' | 'research';
  title?: string;
  description?: string;
  source?: string;
  filter?: string;
  limit?: number;
  content?: string;
  publications?: Publication[];
  items?: NewsItem[] | ResearchItem[];
}

interface ResearchItem {
  title: string;
  subtitle?: string;
  content: string;
  image?: string;
  caption?: string;
}

type PageData =
  | { type: 'about'; id: string; sections: SectionConfig[] }
  | { type: 'publication'; id: string; config: PublicationPageConfig; publications: Publication[] }
  | { type: 'text'; id: string; config: TextPageConfig; content: string }
  | { type: 'card'; id: string; config: CardPageConfig };

export interface HomePageLocaleData {
  author: SiteConfig['author'];
  social: SiteConfig['social'];
  features: SiteConfig['features'];
  enableOnePageMode?: boolean;
  researchInterests?: string[];
  pagesToShow: PageData[];
}

interface HomePageClientProps {
  dataByLocale: Record<string, HomePageLocaleData>;
  defaultLocale: string;
}

export default function HomePageClient({ dataByLocale, defaultLocale }: HomePageClientProps) {
  const locale = useLocaleStore((state) => state.locale);
  const fallback = dataByLocale[defaultLocale] || Object.values(dataByLocale)[0];
  const data = dataByLocale[locale] || fallback;

  if (!data) {
    return null;
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8 bg-background min-h-screen">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-12">
        <div className="lg:col-span-1">
          <Profile
            author={data.author}
            social={data.social}
            features={data.features}
            researchInterests={data.researchInterests}
          />
        </div>

        <div className="lg:col-span-2 space-y-8">
          {data.pagesToShow.map((page) => (
            <section key={page.id} id={page.id} className="scroll-mt-24 space-y-8">
              {page.type === 'about' && page.sections.map((section: SectionConfig) => {
                switch (section.type) {
                  case 'markdown':
                    return (
                      <About
                        key={section.id}
                        content={section.content || ''}
                        title={section.title}
                      />
                    );
                  case 'publications':
                    return (
                      <SelectedPublications
                        key={section.id}
                        publications={section.publications || []}
                        title={section.title}
                        enableOnePageMode={data.enableOnePageMode}
                      />
                    );
                  
case 'list':
  return (
    <News
      key={section.id}
      items={(section.items || []) as NewsItem[]}
      title={section.title}
    />
  );

case 'research': {
  const researchItems = (section.items || []) as ResearchItem[];

  return (
    <motion.div
      key={section.id}
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, delay: 0.2 }}
      className="space-y-6"
    >
      <div className="space-y-3">
        {section.title && (
          <h2 className="font-serif text-2xl font-normal text-primary">
            {section.title}
          </h2>
        )}
        {section.description && (
          <p className="text-primary/75 dark:text-primary/80 leading-relaxed">
            {section.description}
          </p>
        )}
      </div>

      <div className="space-y-8">
        {researchItems.map((item) => (
          <article
            key={item.title}
            className="group grid grid-cols-1 xl:grid-cols-[3fr_2fr] gap-0 overflow-hidden rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-neutral-50/80 dark:bg-neutral-900/40 shadow-sm transition-all duration-300 hover:-translate-y-1 hover:shadow-xl"
          >
            <div className="p-6 md:p-7 bg-neutral-100 dark:bg-neutral-800/80 border-b xl:border-b-0 xl:border-r border-neutral-200 dark:border-neutral-800">
              <h3 className="text-xl font-semibold text-primary mb-2">
                {item.title}
              </h3>

              {item.subtitle && (
                <div className="text-sm font-medium text-accent mb-4">
                  {item.subtitle}
                </div>
              )}

              <p className="text-primary/75 dark:text-primary/80 leading-relaxed text-sm md:text-base">
                {item.content}
              </p>
            </div>

            {item.image && (
              <figure className="relative bg-neutral-100 dark:bg-neutral-800">
                <img
                  src={item.image}
                  alt={item.title}
                  loading="lazy"
                  className="w-full h-full min-h-64 object-cover transition-transform duration-500 ease-out group-hover:scale-105"
                />
                {item.caption && (
                  <figcaption className="px-4 py-2 text-xs text-primary/60 dark:text-primary/70 bg-background/90">
                    {item.caption}
                  </figcaption>
                )}
              </figure>
            )}
          </article>
        ))}
      </div>
    </motion.div>
  );
}

default:
  return null;

                }
              })}
              {page.type === 'publication' && (
                <PublicationsList
                  config={page.config}
                  publications={page.publications}
                  embedded={true}
                />
              )}
              {page.type === 'text' && (
                <TextPage
                  config={page.config}
                  content={page.content}
                  embedded={true}
                />
              )}
              {page.type === 'card' && (
                <CardPage
                  config={page.config}
                  embedded={true}
                />
              )}
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}
