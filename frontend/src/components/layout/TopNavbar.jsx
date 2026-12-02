import React, { useCallback, useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Menu, Search, Bell, ChevronDown, Check } from 'lucide-react';
import { navigationItems } from './Sidebar';
import {
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '../../services/notificationService';

export function TopNavbar({ onOpenMobile, isCollapsed, onToggleCollapse }) {
  const location = useLocation();
  const [bellOpen, setBellOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [recentItems, setRecentItems] = useState([]);

  const refreshBell = useCallback(async () => {
    try {
      const res = await listNotifications({ unreadOnly: false });
      setUnreadCount(res?.unread_count || 0);
      setRecentItems((res?.data || []).slice(0, 5));
    } catch {
      // silent fail in navbar
    }
  }, []);

  useEffect(() => {
    refreshBell();
    const id = setInterval(refreshBell, 30000);
    return () => clearInterval(id);
  }, [refreshBell, location.pathname]);

  const handleMarkRead = async (id) => {
    try {
      await markNotificationRead(id);
      await refreshBell();
    } catch {
      // ignore
    }
  };

  const handleMarkAll = async () => {
    try {
      await markAllNotificationsRead();
      await refreshBell();
    } catch {
      // ignore
    }
  };

  // Determine current route title
  const currentItem = navigationItems.find((item) =>
    location.pathname.startsWith(item.path)
  );
  const pageTitle = currentItem ? currentItem.name : 'Dashboard';

  return (
    <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between border-b border-slate-200 bg-white/95 px-4 sm:px-6 backdrop-blur-sm">
      {/* Left: Mobile Toggle & Page Title / Breadcrumb */}
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobile}
          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900 md:hidden"
          aria-label="Open sidebar menu"
        >
          <Menu className="h-5 w-5" />
        </button>

        <nav aria-label="Breadcrumb" className="flex items-center gap-2">
          <span className="hidden sm:inline text-xs font-medium text-slate-400">
            Platform /
          </span>
          <h1 className="text-base sm:text-lg font-semibold text-slate-900 tracking-tight">
            {pageTitle}
          </h1>
        </nav>
      </div>

      {/* Center: Search UI Placeholder */}
      <div className="hidden sm:flex flex-1 max-w-md mx-6">
        <div className="relative w-full">
          <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-slate-400">
            <Search className="h-4 w-4" />
          </div>
          <input
            type="text"
            readOnly
            placeholder="Search features, roadmaps, skills..."
            className="w-full rounded-lg border border-slate-200 bg-slate-50 py-1.5 pl-9 pr-14 text-xs text-slate-700 placeholder-slate-400 focus:outline-none focus:ring-1 focus:ring-teal-500 cursor-pointer"
          />
          <div className="pointer-events-none absolute inset-y-0 right-0 flex items-center pr-2">
            <kbd className="rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] font-medium text-slate-500 shadow-2xs">
              Ctrl K
            </kbd>
          </div>
        </div>
      </div>

      {/* Right: Notifications & User Profile Menu */}
      <div className="flex items-center gap-2 sm:gap-3">
        <div className="relative">
          <button
            type="button"
            aria-label="Notifications"
            onClick={() => setBellOpen((prev) => !prev)}
            className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900 transition-colors"
          >
            <Bell className="h-5 w-5" />
            {unreadCount > 0 && (
              <span className="absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-teal-600 px-1 text-[10px] font-bold text-white">
                {unreadCount > 99 ? '99+' : unreadCount}
              </span>
            )}
          </button>

          {bellOpen && (
            <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 bg-white shadow-lg z-50">
              <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
                <span className="text-xs font-semibold text-slate-900">
                  Notifications ({unreadCount} unread)
                </span>
                {unreadCount > 0 && (
                  <button
                    type="button"
                    onClick={handleMarkAll}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-teal-700 hover:underline"
                  >
                    <Check className="h-3 w-3" /> Mark all read
                  </button>
                )}
              </div>
              <div className="max-h-72 overflow-y-auto divide-y divide-slate-100">
                {recentItems.length === 0 ? (
                  <p className="p-4 text-center text-xs text-slate-500">No notifications yet.</p>
                ) : (
                  recentItems.map((n) => (
                    <div
                      key={n.id}
                      className={`px-4 py-2.5 text-xs ${n.is_read ? 'bg-white' : 'bg-teal-50/40'}`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p className="font-semibold text-slate-900">{n.title}</p>
                        {!n.is_read && (
                          <button
                            type="button"
                            onClick={() => handleMarkRead(n.id)}
                            className="shrink-0 text-[10px] text-teal-700 hover:underline"
                          >
                            Read
                          </button>
                        )}
                      </div>
                      <p className="mt-0.5 text-slate-600 line-clamp-2">{n.message}</p>
                    </div>
                  ))
                )}
              </div>
              <div className="border-t border-slate-100 px-4 py-2 text-center">
                <Link
                  to="/notifications"
                  onClick={() => setBellOpen(false)}
                  className="text-xs font-semibold text-teal-700 hover:underline"
                >
                  Open Notification Center & Settings
                </Link>
              </div>
            </div>
          )}
        </div>

        <div className="h-5 w-px bg-slate-200" aria-hidden="true" />

        {/* User Profile Menu Placeholder */}
        <div className="flex items-center gap-2 pl-1 cursor-pointer select-none">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-teal-600 text-xs font-semibold text-white shadow-xs">
            NX
          </div>
          <div className="hidden lg:flex flex-col text-left">
            <span className="text-xs font-medium text-slate-900 leading-none">
              Career Explorer
            </span>
            <span className="text-[10px] text-slate-500">Explorer Tier</span>
          </div>
          <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
        </div>
      </div>
    </header>
  );
}
