import { Component, OnInit, inject, signal, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';

import { MatToolbarModule } from '@angular/material/toolbar';
import { MatSidenavModule } from '@angular/material/sidenav';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatChipsModule } from '@angular/material/chips';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatDividerModule } from '@angular/material/divider';
import { MatTooltipModule } from '@angular/material/tooltip';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatExpansionModule } from '@angular/material/expansion';

import { MedwatchService } from './services/medwatch.service';
import { FdaRecall, TriageResponse } from './models/medwatch.model';
import { Lang, TRANSLATIONS } from './i18n/translations';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    MatToolbarModule,
    MatSidenavModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatButtonModule,
    MatIconModule,
    MatChipsModule,
    MatProgressBarModule,
    MatDividerModule,
    MatTooltipModule,
    MatSnackBarModule,
    MatExpansionModule,
  ],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App implements OnInit {
  private readonly service = inject(MedwatchService);
  private readonly snackBar = inject(MatSnackBar);

  // Idioma activo (ES / EN)
  lang = signal<Lang>('es');
  t = computed(() => TRANSLATIONS[this.lang()]);

  // Filtros reactivos
  query = signal('');
  category = signal('ALL');
  fdaClass = signal('ALL');
  limit = signal(25);

  // Estado de la aplicación
  recalls = signal<FdaRecall[]>([]);
  loadingList = signal(false);
  loadingTriage = signal(false);
  selectedRecallId = signal<string | null>(null);
  triageResult = signal<TriageResponse | null>(null);
  errorMsg = signal<string | null>(null);
  guideOpen = signal(false);

  // KPIs
  totalCount = computed(() => this.recalls().length);
  class1Count = computed(() => this.recalls().filter((r) => r.classification === 'Class I').length);
  drugCount = computed(() => this.recalls().filter((r) => r.category === 'DRUG').length);
  deviceCount = computed(() => this.recalls().filter((r) => r.category === 'DEVICE').length);

  ngOnInit(): void {
    this.loadRecalls();
  }

  toggleLang(): void {
    this.lang.update((current) => (current === 'es' ? 'en' : 'es'));
  }

  loadRecalls(): void {
    this.loadingList.set(true);
    this.errorMsg.set(null);

    this.service
      .getRecalls(this.query(), this.category(), this.fdaClass(), this.limit())
      .subscribe({
        next: (res) => {
          this.recalls.set(res.items);
          this.loadingList.set(false);
        },
        error: () => {
          this.errorMsg.set(this.t().errApi);
          this.loadingList.set(false);
        },
      });
  }

  applyPreset(preset: 'class1' | 'sterility' | 'contamination' | 'devices' | 'reset'): void {
    if (preset === 'reset') {
      this.query.set('');
      this.category.set('ALL');
      this.fdaClass.set('ALL');
      this.notify(this.t().toastReset);
    } else if (preset === 'class1') {
      this.query.set('');
      this.category.set('ALL');
      this.fdaClass.set('Class I');
      this.notify(this.t().toastClass1);
    } else if (preset === 'sterility') {
      this.query.set('sterility');
      this.category.set('DRUG');
      this.fdaClass.set('ALL');
    } else if (preset === 'contamination') {
      this.query.set('contamination');
      this.category.set('ALL');
      this.fdaClass.set('ALL');
    } else if (preset === 'devices') {
      this.query.set('');
      this.category.set('DEVICE');
      this.fdaClass.set('ALL');
    }
    this.loadRecalls();
  }

  clearSearch(): void {
    this.query.set('');
    this.loadRecalls();
  }

  triggerTriage(recall: FdaRecall): void {
    this.selectedRecallId.set(recall.recall_number);
    this.loadingTriage.set(true);
    this.triageResult.set(null);
    this.errorMsg.set(null);

    this.service.runTriage(recall.recall_number).subscribe({
      next: (res) => {
        this.triageResult.set(res);
        this.loadingTriage.set(false);
        this.notify(`${this.t().toastTriageOk} ${recall.recall_number}`);
      },
      error: () => {
        this.errorMsg.set(this.t().errTriage);
        this.loadingTriage.set(false);
      },
    });
  }

  copyHash(hash: string): void {
    navigator.clipboard.writeText(hash);
    this.notify(this.t().toastHashCopied);
  }

  exportTriageJson(): void {
    const res = this.triageResult();
    if (!res?.triage) return;

    const payload = {
      exported_at: new Date().toISOString(),
      source: 'Vertex-MedWatch (Vertex Coders LLC)',
      record_hash_sha256: res.record_hash,
      triage: res.triage,
    };

    const filename = `triage-${res.triage.recall_id}.json`;
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
    this.notify(`${this.t().toastExported} ${filename}`);
  }

  toggleGuide(): void {
    this.guideOpen.update((v) => !v);
  }

  getClassSeverity(fdaClass: string): 'critical' | 'warning' | 'info' {
    if (fdaClass === 'Class I') return 'critical';
    if (fdaClass === 'Class II') return 'warning';
    return 'info';
  }

  private notify(msg: string): void {
    this.snackBar.open(msg, 'OK', { duration: 2800, horizontalPosition: 'end', verticalPosition: 'bottom' });
  }
}