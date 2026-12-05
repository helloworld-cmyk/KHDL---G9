import React from 'react';
import { AlertTriangle } from 'lucide-react';

interface ErrorBoundaryProps {
  /** Đổi màn hình, thành phố hoặc năm thì thử vẽ lại. */
  resetKey: string;
  children: React.ReactNode;
}

interface ErrorBoundaryState {
  error: Error | null;
}

/**
 * Một màn hình lỗi khi vẽ thì chỉ màn đó hiện thông báo; thanh bên, đầu trang và các màn khác
 * vẫn dùng được, thay vì trắng cả trang.
 */
export class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error('Screen render failed', error, info.componentStack);
  }

  componentDidUpdate(prev: ErrorBoundaryProps) {
    if (prev.resetKey !== this.props.resetKey && this.state.error) {
      this.setState({ error: null });
    }
  }

  render() {
    if (this.state.error) {
      return (
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-900">
          <div className="flex items-center gap-2 font-bold">
            <AlertTriangle className="h-4 w-4 text-red-600" />
            Màn hình này gặp lỗi khi hiển thị
          </div>
          <p className="mt-1 text-xs text-red-700">
            Chọn thành phố, năm hoặc màn hình khác để tiếp tục. Chi tiết: {this.state.error.message}
          </p>
        </div>
      );
    }
    return this.props.children;
  }
}
