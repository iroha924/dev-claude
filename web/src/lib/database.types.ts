// Supabase MCP の generate_typescript_types の出力（2026-08-06）。
// スキーマを変えたら再生成して差し替える。
//
// 生成そのままではなく 2 点だけ変えている(再生成時に差し戻さないこと):
//   - シングルクォートへ整形(このリポジトリの biome 設定に合わせた)
//   - 末尾のヘルパー型を Tables / Enums の 2 つに絞った。このアプリは読み取り専用で
//     TablesInsert / TablesUpdate / CompositeTypes を使わない
export type Json = string | number | boolean | null | { [key: string]: Json | undefined } | Json[]

export type Database = {
  __InternalSupabase: {
    PostgrestVersion: '14.15'
  }
  public: {
    Tables: {
      app_owner: {
        Row: {
          created_at: string
          note: string | null
          user_id: string
        }
        Insert: {
          created_at?: string
          note?: string | null
          user_id: string
        }
        Update: {
          created_at?: string
          note?: string | null
          user_id?: string
        }
        Relationships: []
      }
      document_chunks: {
        Row: {
          content: string
          document_id: number
          embed_input: string
          embedding: string
          id: number
          seq: number
        }
        Insert: {
          content: string
          document_id: number
          embed_input: string
          embedding: string
          id?: never
          seq: number
        }
        Update: {
          content?: string
          document_id?: number
          embed_input?: string
          embedding?: string
          id?: never
          seq?: number
        }
        Relationships: [
          {
            foreignKeyName: 'document_chunks_document_id_fkey'
            columns: ['document_id']
            isOneToOne: false
            referencedRelation: 'documents'
            referencedColumns: ['id']
          },
        ]
      }
      documents: {
        Row: {
          anchor: string | null
          body: string
          file_path: string
          heading_level: number
          id: number
          kind: string
          synced_at: string
          title: string
        }
        Insert: {
          anchor?: string | null
          body: string
          file_path: string
          heading_level: number
          id?: never
          kind: string
          synced_at?: string
          title: string
        }
        Update: {
          anchor?: string | null
          body?: string
          file_path?: string
          heading_level?: number
          id?: never
          kind?: string
          synced_at?: string
          title?: string
        }
        Relationships: []
      }
      freshness: {
        Row: {
          path: string
          verified_on: string | null
        }
        Insert: {
          path: string
          verified_on?: string | null
        }
        Update: {
          path?: string
          verified_on?: string | null
        }
        Relationships: []
      }
      knowledge_chunks: {
        Row: {
          content: string
          embed_input: string
          embedding: string
          id: number
          item_id: number
          seq: number
        }
        Insert: {
          content: string
          embed_input: string
          embedding: string
          id?: never
          item_id: number
          seq: number
        }
        Update: {
          content?: string
          embed_input?: string
          embedding?: string
          id?: never
          item_id?: number
          seq?: number
        }
        Relationships: [
          {
            foreignKeyName: 'knowledge_chunks_item_id_fkey'
            columns: ['item_id']
            isOneToOne: false
            referencedRelation: 'knowledge_items'
            referencedColumns: ['id']
          },
        ]
      }
      knowledge_items: {
        Row: {
          added_note: string | null
          added_on: string
          applied_to: string[]
          body: string
          file_path: string
          id: number
          source_date: string | null
          source_date_kind: Database['public']['Enums']['source_date_kind'] | null
          source_raw: string
          source_title: string | null
          source_url: string | null
          status: Database['public']['Enums']['application_status']
          status_detail: string | null
          synced_at: string
          title: string
          topic: string
          unverified_note: string | null
        }
        Insert: {
          added_note?: string | null
          added_on: string
          applied_to?: string[]
          body: string
          file_path: string
          id?: never
          source_date?: string | null
          source_date_kind?: Database['public']['Enums']['source_date_kind'] | null
          source_raw: string
          source_title?: string | null
          source_url?: string | null
          status: Database['public']['Enums']['application_status']
          status_detail?: string | null
          synced_at?: string
          title: string
          topic: string
          unverified_note?: string | null
        }
        Update: {
          added_note?: string | null
          added_on?: string
          applied_to?: string[]
          body?: string
          file_path?: string
          id?: never
          source_date?: string | null
          source_date_kind?: Database['public']['Enums']['source_date_kind'] | null
          source_raw?: string
          source_title?: string | null
          source_url?: string | null
          status?: Database['public']['Enums']['application_status']
          status_detail?: string | null
          synced_at?: string
          title?: string
          topic?: string
          unverified_note?: string | null
        }
        Relationships: []
      }
      repo_files: {
        Row: {
          bytes: number
          content: string
          ext: string
          path: string
          synced_at: string
        }
        Insert: {
          bytes: number
          content: string
          ext: string
          path: string
          synced_at?: string
        }
        Update: {
          bytes?: number
          content?: string
          ext?: string
          path?: string
          synced_at?: string
        }
        Relationships: []
      }
      proposals: {
        Row: {
          attempts: number
          branch: string | null
          findings: string[]
          id: number
          pr_url: string | null
          proposed_on: string
          reason: string | null
          source_url: string | null
          status: Database['public']['Enums']['proposal_status']
          title: string
        }
        Insert: {
          attempts?: number
          branch?: string | null
          findings?: string[]
          id?: never
          pr_url?: string | null
          proposed_on: string
          reason?: string | null
          source_url?: string | null
          status: Database['public']['Enums']['proposal_status']
          title: string
        }
        Update: {
          attempts?: number
          branch?: string | null
          findings?: string[]
          id?: never
          pr_url?: string | null
          proposed_on?: string
          reason?: string | null
          source_url?: string | null
          status?: Database['public']['Enums']['proposal_status']
          title?: string
        }
        Relationships: []
      }
      scorecards: {
        Row: {
          area_scores: Json
          highlights: string[]
          id: number
          method: string
          note: string | null
          open_findings: number | null
          prev_score: number | null
          score: number
          scored_on: string
          seq: number
        }
        Insert: {
          area_scores: Json
          highlights?: string[]
          id?: never
          method: string
          note?: string | null
          open_findings?: number | null
          prev_score?: number | null
          score: number
          scored_on: string
          seq?: number
        }
        Update: {
          area_scores?: Json
          highlights?: string[]
          id?: never
          method?: string
          note?: string | null
          open_findings?: number | null
          prev_score?: number | null
          score?: number
          scored_on?: string
          seq?: number
        }
        Relationships: []
      }
      timeline_items: {
        Row: {
          id: number
          note: string | null
          run_date: string
          source: string
          title: string
          triage: Database['public']['Enums']['triage_level']
          url: string | null
        }
        Insert: {
          id?: never
          note?: string | null
          run_date: string
          source: string
          title: string
          triage: Database['public']['Enums']['triage_level']
          url?: string | null
        }
        Update: {
          id?: never
          note?: string | null
          run_date?: string
          source?: string
          title?: string
          triage?: Database['public']['Enums']['triage_level']
          url?: string | null
        }
        Relationships: []
      }
    }
    Views: {
      [_ in never]: never
    }
    Functions: {
      search_candidates: {
        Args: {
          query_embedding: string
          query_text: string
          total_limit?: number
          txt_limit?: number
          txt_threshold?: number
          vec_limit?: number
        }
        Returns: {
          added_on: string
          chunk_id: number
          content: string
          embed_input: string
          item_id: number
          source_url: string
          status: Database['public']['Enums']['application_status']
          status_detail: string
          title: string
          topic: string
          txt_similarity: number
          vec_similarity: number
        }[]
      }
      search_documents: {
        Args: {
          query_embedding: string
          query_text: string
          total_limit?: number
          txt_limit?: number
          txt_threshold?: number
          vec_limit?: number
        }
        Returns: {
          anchor: string
          chunk_id: number
          content: string
          document_id: number
          embed_input: string
          file_path: string
          kind: string
          title: string
          txt_similarity: number
          vec_similarity: number
        }[]
      }
    }
    Enums: {
      application_status: '反映済み' | '検討中' | '見送り'
      proposal_status: 'planned' | 'pending' | 'open' | 'merged' | 'rejected'
      source_date_kind: 'published' | 'retrieved'
      triage_level: 'S' | 'A' | 'B'
    }
    CompositeTypes: {
      [_ in never]: never
    }
  }
}

type DefaultSchema = Database['public']

export type Tables<T extends keyof DefaultSchema['Tables']> = DefaultSchema['Tables'][T]['Row']

export type Enums<T extends keyof DefaultSchema['Enums']> = DefaultSchema['Enums'][T]

export const Constants = {
  public: {
    Enums: {
      application_status: ['反映済み', '検討中', '見送り'],
      proposal_status: ['planned', 'pending', 'open', 'merged', 'rejected'],
      source_date_kind: ['published', 'retrieved'],
      triage_level: ['S', 'A', 'B'],
    },
  },
} as const
