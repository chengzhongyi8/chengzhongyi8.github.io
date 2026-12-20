"use client";

import { useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  MagnifyingGlassIcon,
  FunnelIcon,
  CalendarIcon,
  BookOpenIcon,
} from "@heroicons/react/24/outline";
import { Publication } from "@/types/publication";
import { PublicationPageConfig } from "@/types/page";
import { cn } from "@/lib/utils";
import { useMessages } from "@/lib/i18n/useMessages";
import FormattedBibTeXText from "./FormattedBibTeXText";

interface PublicationsListProps {
  config: PublicationPageConfig;
  publications: Publication[];
  embedded?: boolean;
}

export default function PublicationsList({
  config,
  publications,
  embedded = false,
}: PublicationsListProps) {
  const messages = useMessages();
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedYear, setSelectedYear] = useState<number | "all">("all");
  const [selectedType, setSelectedType] = useState<string | "all">("all");
  const [showFilters, setShowFilters] = useState(false);

  const years = useMemo(() => {
    const uniqueYears = Array.from(new Set(publications.map((p) => p.year)));
    return uniqueYears.sort((a, b) => b - a);
  }, [publications]);

  const types = useMemo(() => {
    const uniqueTypes = Array.from(new Set(publications.map((p) => p.type)));
    return uniqueTypes.sort();
  }, [publications]);

  const filteredPublications = useMemo(() => {
    return publications.filter((pub) => {
      const query = searchQuery.toLowerCase();
      const matchesSearch =
        pub.title.toLowerCase().includes(query) ||
        pub.authors.some((author) => author.name.toLowerCase().includes(query)) ||
        pub.journal?.toLowerCase().includes(query) ||
        pub.conference?.toLowerCase().includes(query);

      const matchesYear = selectedYear === "all" || pub.year === selectedYear;
      const matchesType = selectedType === "all" || pub.type === selectedType;

      return matchesSearch && matchesYear && matchesType;
    });
  }, [publications, searchQuery, selectedYear, selectedType]);

  const groupedPublications = useMemo(() => {
    const grouped = new Map<number, Publication[]>();

    filteredPublications.forEach((pub) => {
      if (!grouped.has(pub.year)) {
        grouped.set(pub.year, []);
      }
      grouped.get(pub.year)?.push(pub);
    });

    return Array.from(grouped.entries())
      .sort(([a], [b]) => b - a)
      .map(([year, pubs]) => ({
        year,
        publications: pubs,
      }));
  }, [filteredPublications]);

  const formatVenue = (pub: Publication) => {
    const venue = pub.journal || pub.conference;
    const volumeIssue = pub.volume
      ? `${pub.volume}${pub.issue ? `(${pub.issue})` : ""}`
      : "";
    const pages = pub.pages ? pub.pages : "";

    return { venue, volumeIssue, pages };
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, delay: 0.4 }}
    >
      <div className="mb-8">
        <h1
          className={`${embedded ? "text-2xl" : "text-4xl"} font-serif font-bold text-primary mb-4`}
        >
          {config.title}
        </h1>
        {config.description && (
          <p
            className={`${embedded ? "text-base" : "text-lg"} text-primary/65 max-w-2xl`}
          >
            {config.description}
          </p>
        )}
      </div>

      {/* Search and Filter Controls */}
      <div className="mb-10 space-y-4">
        <div className="flex flex-col sm:flex-row gap-4">
          <div className="relative flex-grow">
            <MagnifyingGlassIcon className="absolute left-3 top-1/2 transform -translate-y-1/2 h-5 w-5 text-neutral-400" />
            <input
              type="text"
              placeholder={messages.publications.searchPlaceholder}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-10 pr-4 py-2 rounded-lg border border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 text-neutral-900 dark:text-neutral-100 placeholder:text-neutral-400 dark:placeholder:text-neutral-500 focus:ring-2 focus:ring-accent focus:border-transparent transition-all duration-200"
            />
          </div>
          <button
            onClick={() => setShowFilters(!showFilters)}
            className={cn(
              "flex items-center justify-center px-4 py-2 rounded-lg border transition-all duration-200",
              showFilters
                ? "bg-accent text-white border-accent"
                : "bg-white dark:bg-neutral-900 border-neutral-200 dark:border-neutral-700 text-neutral-600 dark:text-neutral-300 hover:border-accent hover:text-accent",
            )}
          >
            <FunnelIcon className="h-5 w-5 mr-2" />
            {messages.publications.filters}
          </button>
        </div>

        <AnimatePresence>
          {showFilters && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              className="overflow-hidden"
            >
              <div className="p-4 bg-neutral-50 dark:bg-neutral-800/50 rounded-lg border border-neutral-200 dark:border-neutral-800 flex flex-wrap gap-6">
                <div className="space-y-2">
                  <label className="text-sm font-medium text-neutral-700 dark:text-neutral-300 flex items-center">
                    <CalendarIcon className="h-4 w-4 mr-1" />{" "}
                    {messages.publications.year}
                  </label>
                  <div className="flex flex-wrap gap-2">
                    <button
                      onClick={() => setSelectedYear("all")}
                      className={cn(
                        "px-3 py-1 text-xs rounded-full transition-colors",
                        selectedYear === "all"
                          ? "bg-accent text-white"
                          : "bg-white dark:bg-neutral-800 text-neutral-600 hover:bg-neutral-100 dark:hover:bg-neutral-700",
                      )}
                    >
                      {messages.common.all}
                    </button>
                    {years.map((year) => (
                      <button
                        key={year}
                        onClick={() => setSelectedYear(year)}
                        className={cn(
                          "px-3 py-1 text-xs rounded-full transition-colors",
                          selectedYear === year
                            ? "bg-accent text-white"
                            : "bg-white dark:bg-neutral-800 text-neutral-600 hover:bg-neutral-100 dark:hover:bg-neutral-700",
                        )}
                      >
                        {year}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-medium text-neutral-700 dark:text-neutral-300 flex items-center">
                    <BookOpenIcon className="h-4 w-4 mr-1" />{" "}
                    {messages.publications.type}
                  </label>
                  <div className="flex flex-wrap gap-2">
                    <button
                      onClick={() => setSelectedType("all")}
                      className={cn(
                        "px-3 py-1 text-xs rounded-full transition-colors",
                        selectedType === "all"
                          ? "bg-accent text-white"
                          : "bg-white dark:bg-neutral-800 text-neutral-600 hover:bg-neutral-100 dark:hover:bg-neutral-700",
                      )}
                    >
                      {messages.common.all}
                    </button>
                    {types.map((type) => (
                      <button
                        key={type}
                        onClick={() => setSelectedType(type)}
                        className={cn(
                          "px-3 py-1 text-xs rounded-full capitalize transition-colors",
                          selectedType === type
                            ? "bg-accent text-white"
                            : "bg-white dark:bg-neutral-800 text-neutral-600 hover:bg-neutral-100 dark:hover:bg-neutral-700",
                        )}
                      >
                        {type.replace("-", " ")}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Year-grouped publication list */}
      {filteredPublications.length === 0 ? (
        <div className="text-center py-12 text-primary/60">
          {messages.publications.noResults}
        </div>
      ) : (
        <div className="space-y-12">
          {groupedPublications.map((group) => (
            <section key={group.year}>
              <h2 className="text-2xl md:text-3xl font-semibold tracking-tight text-primary mb-5 border-b border-neutral-200 dark:border-neutral-700 pb-2">
                {group.year}
              </h2>

              <ol className="space-y-6">
                {group.publications.map((pub, index) => {
                  const { venue, volumeIssue, pages } = formatVenue(pub);

                  return (
                    <motion.li
                      key={pub.id}
                      initial={{ opacity: 0, y: 10 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.3, delay: 0.04 * index }}
                      className="grid grid-cols-[2.25rem_1fr] gap-3 text-primary/80"
                    >
                      <div className="pt-0.5 text-right text-xl font-semibold text-primary/55">
                        {index + 1}.
                      </div>

                      <div className="leading-relaxed text-base md:text-lg text-primary/80">
                        <span>
                          {pub.authors.map((author, idx) => (
                            <span key={idx}>
                              <span
                                className={cn(
                                  author.isHighlighted && "font-bold text-primary",
                                )}
                              >
                                {author.name}
                              </span>
                              {author.isCoAuthor && (
                                <sup className="ml-0.5 text-primary/70">#</sup>
                              )}
                              {author.isCorresponding && (
                                <sup className="ml-0.5 text-accent">*</sup>
                              )}
                              {idx < pub.authors.length - 1 && ", "}
                            </span>
                          ))}
                        </span>{" "}

                        <span>({pub.year}). </span>

                        <span>
                          <FormattedBibTeXText
                            nodes={pub.titleNodes}
                            fallback={pub.title}
                          />
                        </span>
                        <span>. </span>

                        {venue && (
                          <>
                            {pub.doi ? (
                              <a
                                href={`https://doi.org/${pub.doi}`}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="font-serif italic text-accent hover:underline"
                              >
                                {venue}
                              </a>
                            ) : (
                              <span className="font-serif italic text-accent">
                                {venue}
                              </span>
                            )}
                            {(volumeIssue || pages) && <span>, </span>}
                          </>
                        )}

                        {volumeIssue && <span>{volumeIssue}</span>}
                        {volumeIssue && pages && <span>, </span>}
                        {pages && <span>{pages}</span>}
                        <span>.</span>

                        {(pub.citations || pub.citationSource) && (
                          <span className="ml-2 inline-flex align-middle gap-1">
                            {pub.citations && (
                              <span
                                title={
                                  pub.citationUpdated
                                    ? `Updated: ${pub.citationUpdated}`
                                    : undefined
                                }
                                className="inline-flex items-center rounded border border-primary/30 bg-primary/5 px-1.5 py-0.5 text-[11px] leading-none text-primary/80"
                              >
                                Cited by {pub.citations}
                              </span>
                            )}
                            {pub.citationSource && (
                              <span
                                title={pub.citationSource}
                                className="inline-flex items-center rounded border border-primary/30 bg-primary/5 px-1.5 py-0.5 text-[11px] leading-none text-primary/80"
                              >
                                {pub.citationSource === "Google Scholar"
                                  ? "GS"
                                  : pub.citationSource}
                              </span>
                            )}
                          </span>
                        )}
                      </div>
                    </motion.li>
                  );
                })}
              </ol>
            </section>
          ))}
        </div>
      )}
    </motion.div>
  );
}
